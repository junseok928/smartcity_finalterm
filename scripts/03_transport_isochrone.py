"""
03_transport_isochrone.py
===========================
3-2. 교통망(Transport) — 등시간권 분석.

데이터: subway_network.zip (제공자료)
  - network/nodes.tsv  : 역(node) id, 노선명, 역명, 좌표(x_5179,y_5179/lng,lat),
                          개통일(begin), effective_begin
  - network/links.tsv  : 구간(edge) fromNode, toNode, 방향별 소요시간(초)
  - opening.tsv         : 주요 개통/계획 일정. "현재" 시점이 명시되어 있어
                          이 시점 이후 개통(예정) 노선은 분석에서 제외한다.

핵심역 정의
  - 판교: "판교" 역명을 가진 모든 노드(신분당선, 경강선 — 환승역이라 노드 2개)
  - 청라: "청라국제도시" 역명 노드(공항철도)

처리 절차
  1) cutoff(분석 기준일, opening.tsv의 "현재" 행) 이전에 개통한 노드/링크만 추려
     양방향 가중치 그래프(scipy.sparse.csr_matrix)를 구성한다.
  2) scipy.sparse.csgraph.dijkstra로 핵심역에서 전체 역까지 최단 이동시간을 구한다.
  3) 30분(1800초)/60분(3600초) 이내 도달 역을 모아 환승역 중복(같은 역명, 다른
     노드)을 제거한 �이 "역세권 인구/종사자/사업체"(역 중심 750m 버퍼와 SGIS
     집계구 면적교차로 사전 계산해 둔 값, 04번 스크립트 참고)를 합산한다.
  4) 0~90분을 5분 간격으로 반복해 누적접근성곡선을 만든다.
  5) 보조지표: 핵심역 750m/500m/1km 버퍼와 구역계 폴리곤의 교차비율(역세권
     면적비율), OSM 차도(도로광장 등급)의 구역계 내 총길이/면적으로 도로망
     밀도(km/km^2)를 구한다.
"""
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

CUTOFF_DATE = "2026-05-04"  # opening.tsv "현재" 시점


def load_network(nodes_tsv: str, links_tsv: str, cutoff: str = CUTOFF_DATE):
    nodes = pd.read_csv(nodes_tsv, sep="\t")
    links = pd.read_csv(links_tsv, sep="\t")

    nodes["eff"] = nodes["effective_begin"].fillna(nodes["begin"])
    active_ids = set(nodes[nodes["eff"] <= cutoff]["id"])

    active_links = links[
        (links["begin"] <= cutoff)
        & links["fromNode"].isin(active_ids)
        & links["toNode"].isin(active_ids)
    ]

    n = len(nodes)
    u, v = active_links["fromNode"].to_numpy(), active_links["toNode"].to_numpy()
    src = np.concatenate([u, v])
    dst = np.concatenate([v, u])
    cost = np.concatenate(
        [active_links["timeFT"].to_numpy(), active_links["timeTF"].to_numpy()]
    ).astype(np.float64)
    adjacency = csr_matrix((cost, (src, dst)), shape=(n, n))
    return nodes, adjacency


def isochrone_stats(nodes, adjacency, station_ids, cutoff_sec, station_pop_emp_biz):
    """station_pop_emp_biz: nodes와 같은 길이의 DataFrame, station_pop/emp/biz 컬럼 포함
    (각 역 750m 버퍼와 SGIS 집계구 면적교차로 미리 계산된 값, 04번 스크립트에서 생성)"""
    dist = dijkstra(adjacency, indices=station_ids, min_only=True)
    reachable = nodes[dist <= cutoff_sec].drop_duplicates(subset="statnm")
    return {
        "stations": len(reachable),
        "population": int(reachable["station_pop"].sum()),
        "employment": int(reachable["station_emp"].sum()),
        "business": int(reachable["station_biz"].sum()),
    }


def accumulation_curve(nodes, adjacency, station_ids, max_minute=90, step=5):
    dist_sec = dijkstra(adjacency, indices=station_ids, min_only=True)
    dist_min = dist_sec / 60
    curve = []
    for t in range(0, max_minute + 1, step):
        sub = nodes[dist_min <= t].drop_duplicates(subset="statnm")
        curve.append({
            "minute": t,
            "stations": len(sub),
            "population": int(sub["station_pop"].sum()),
            "employment": int(sub["station_emp"].sum()),
            "business": int(sub["station_biz"].sum()),
        })
    return curve


if __name__ == "__main__":
    print(__doc__)

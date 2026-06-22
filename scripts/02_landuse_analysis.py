"""
02_landuse_analysis.py
=======================
3-1. 토지이용(Land Use) 4개 지표를 계산한다.

(1) 용도지역 구성비
    VWorld 토지이용계획정보(LT_C_LHBLPN)의 blocktype을 7개 그룹(업무/상업/복합/
    주거/공원녹지/도로광장/기타)으로 묶고, 구역계 폴리곤과 교차(intersection)한
    면적을 그룹별로 합산해 비율을 낸다. Point/LineString 속성(도로 일부 등)은
    면적 계산에서 제외되므로 "분석가능 면적"이 구역계 전체 면적보다 작을 수 있다.

(2) 토지이용 혼합도(LUM, Land Use Mix)
    위 그룹별 비율(p_i)로 Shannon entropy를 구하고 최대엔트로피(log n)로
    정규화한다. LUM = H / H_max, 0(단일용도) ~ 1(균등혼합).

(3) 건축물 주용도 구성비 / (4) 개발 실현 정도(평균 용적률, 필지 건물보유비율)
    건축물대장(01.기본개요+03.표제부)에는 좌표가 없어 구역계 폴리곤과 직접
    공간조인이 불가능하다. 따라서 다음 절차로 PNU(필지고유번호, 19자리)를
    "다리" 삼아 연결한다.

      a) 건축물대장의 시군구코드(5)+법정동코드(5)+대지구분코드(1)+번(4)+지(4)
         를 이어붙여 표준 PNU 19자리를 직접 조립한다.
         ※ 대지구분코드 표기 체계가 두 데이터 간에 다르므로 보정이 필요하다.
           건축물대장: 0=대지, 1=산   /   VWorld 연속지적도: 1=대지, 2=산
      b) VWorld 연속지적도(LP_PA_CBND_BUBUN, 구역계 bbox로 조회)가 제공하는
         필지별 pnu 속성과 비교하여 "구역계 안에 있는 필지의 PNU 집합"을 구한다.
      c) 건축물대장 표제부를 그 PNU로 필터링하고, 주부속구분코드명='주건축물'
         인 행만 남겨 중복(부속건축물) 집계를 방지한다.
      d) 주용도코드명을 6개 그룹으로 묶어 연면적 합계 비율을 낸다.
      e) 평균 용적률 = 연면적 합 / 대지면적 합(건물이 있는 필지만, PNU 중복제거)
      f) 건물보유 필지비율 = 건물이 있는 필지 PNU 수 / 구역계 전체 필지 수
"""
import json
import math
import pandas as pd
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform

TRANSFORMER_4326_TO_5179 = Transformer.from_crs("EPSG:4326", "EPSG:5179", always_xy=True)

BLOCKTYPE_GROUP = {
    "업무시설": "업무", "업무시설기타": "업무", "도시지원시설용지": "업무", "투자유치용지": "업무",
    "중심상업": "상업", "근린상업": "상업", "상업시설": "상업",
    "복합시설용지기타": "복합", "주상복합": "복합",
    "아파트": "주거", "단독주택": "주거", "연립": "주거", "공동주택": "주거",
    "근린공원": "공원녹지", "어린이공원": "공원녹지", "완충녹지": "공원녹지",
    "경관녹지": "공원녹지", "역사공원": "공원녹지",
    "도로": "도로광장", "보행자전용도로": "도로광장", "일반광장": "도로광장",
    "교통광장": "도로광장", "주차장": "도로광장",
}

BUILDING_USE_GROUP = {
    "업무시설": "업무", "업무시설(오피스텔)": "업무",
    "제1종근린생활시설": "근생", "제2종근린생활시설": "근생",
    "공동주택": "주거", "단독주택": "주거", "다세대주택": "주거", "연립주택": "주거",
    "교육연구시설": "교육연구",
    "판매시설": "상업", "숙박시설": "상업", "숙박시설(생활형숙박시설)": "상업",
}


def group_of(blocktype: str) -> str:
    return BLOCKTYPE_GROUP.get(blocktype, "기타")


def landuse_group_share(zone_geojson_path: str, landuse_geojson_path: str):
    """(1)(2) 용도지역 구성비 + LUM 계산"""
    with open(zone_geojson_path, encoding="utf-8") as f:
        zone = shape(json.load(f)["features"][0]["geometry"])
    zone_5179 = transform(lambda x, y: TRANSFORMER_4326_TO_5179.transform(x, y), zone)

    with open(landuse_geojson_path, encoding="utf-8") as f:
        landuse = json.load(f)

    group_area, total = {}, 0.0
    for feat in landuse["features"]:
        geom = shape(feat["geometry"])
        if geom.geom_type not in ("Polygon", "MultiPolygon"):
            continue
        geom_5179 = transform(lambda x, y: TRANSFORMER_4326_TO_5179.transform(x, y), geom)
        if not geom_5179.is_valid:
            geom_5179 = geom_5179.buffer(0)
        inter = geom_5179.intersection(zone_5179)
        if inter.is_empty:
            continue
        grp = group_of(feat["properties"].get("blocktype"))
        group_area[grp] = group_area.get(grp, 0.0) + inter.area
        total += inter.area

    share_pct = {g: round(a / total * 100, 1) for g, a in group_area.items()} if total else {}

    # Shannon entropy 기반 LUM
    shares = [v / 100 for v in share_pct.values() if v > 0]
    if len(shares) > 1:
        h = -sum(s * math.log(s) for s in shares)
        lum = round(h / math.log(len(shares)), 3)
    else:
        lum = 0.0

    return {
        "zone_area_m2": round(zone_5179.area, 1),
        "landuse_analyzed_m2": round(total, 1),
        "landuse_analyzed_pct": round(total / zone_5179.area * 100, 1) if zone_5179.area else 0,
        "landuse_group_share": share_pct,
        "landuse_mix_lum": lum,
    }


def make_pnu(row: pd.Series) -> str:
    """건축물대장 행 -> 표준 PNU 19자리 (대지구분코드 보정 포함)"""
    sigungu = str(row["시군구코드"]).zfill(5)
    dong = str(row["법정동코드"]).zfill(5)
    san = "2" if row["대지구분코드"] == 1 else "1"  # 건축물대장(0/1) -> 연속지적도(1/2) 보정
    bon = str(row["번"]).zfill(4)
    bu = str(row["지"]).zfill(4)
    return sigungu + dong + san + bon + bu


def building_use_analysis(parcel_pnus: set, building_pyojeibu_csv: str):
    """(3)(4) 건축물 주용도 구성비 + 평균 용적률 + 건물보유 필지비율"""
    df = pd.read_csv(building_pyojeibu_csv, encoding="utf-8", low_memory=False)
    df["pnu"] = df.apply(make_pnu, axis=1)
    matched = df[df["pnu"].isin(parcel_pnus)].copy()

    n_with_building = matched["pnu"].nunique()
    building_parcel_ratio_pct = round(n_with_building / len(parcel_pnus) * 100, 1)

    main_only = matched[matched["주부속구분코드명"] == "주건축물"].copy()
    main_only["group"] = main_only["주용도코드명"].map(lambda x: BUILDING_USE_GROUP.get(x, "기타"))

    total_area = main_only["연면적(㎡)"].sum()
    use_share = (main_only.groupby("group")["연면적(㎡)"].sum() / total_area * 100).round(1).to_dict()

    land_area = matched.drop_duplicates("pnu")["대지면적(㎡)"].sum()
    avg_far_pct = round(total_area / land_area * 100, 1) if land_area else 0.0

    return {
        "building_use_share": use_share,
        "building_floor_area_m2": round(total_area),
        "building_avg_far_pct": avg_far_pct,
        "building_parcel_ratio_pct": building_parcel_ratio_pct,
    }


if __name__ == "__main__":
    print(__doc__)

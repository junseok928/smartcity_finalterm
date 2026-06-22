"""
04_socio_demographics.py
==========================
3-3. 인구사회(Socio-demographics) 지표 + 역세권 통계(03번 스크립트 입력용) 계산.

데이터 출처(전부 SGIS 통계지리정보서비스, 2025년기준)
  - 인구총괄(총인구) 2024              -> population
  - 가구총괄 2024                      -> household_count
  - 산업분류별(10차 대분류) 총괄사업체수/종사자수 2023 -> business_count, employment
  - 산업분류별(10차 대분류) 사업체수 2023(업종별 세분)  -> industry_share_pct

공통 처리 방식: "면적교차비율 가중합"
  전국 집계구(OA) 경계 shapefile(bnd_oa_00_2025_2Q.shp, EPSG:5179)과 구역계
  폴리곤을 교차시켜, 각 집계구가 구역계와 겹치는 면적 비율(ratio)만큼 그
  집계구의 통계값을 가중해 합산한다.
      zone_value = Σ( oa_value_i × intersection_area_i / oa_area_i )
  이는 "8강 공간단위 통합" 문제에 대한 본 프로젝트의 처리 방식이며, 집계구가
  구역계보다 훨씬 큰 경우(특히 청라처럼 작은 구역계) 추정값이 실제와 차이가
  날 수 있다는 한계가 있다(보고서 5장 "분석의 한계" 참고).

산업분류 코드(cp_bnu_001~019)의 한글 명칭은 SGIS 소지역통계 코드집
(statistics_code.xls, 시트 "집계구·행정동", 10차 표준산업분류 섹션)에서
가져왔다. 이 파일은 자료를 신청할 때 함께 제공되는 "(참고) SGIS 소지역
통계 이용매뉴얼/코드집"에 포함되어 있다.

직주비 = employment / population
"""
import json
import pandas as pd
import geopandas as gpd
from pyproj import Transformer
from shapely.geometry import shape, Point
from shapely.ops import transform

TRANSFORMER_4326_TO_5179 = Transformer.from_crs("EPSG:4326", "EPSG:5179", always_xy=True)


def load_oa_with_stats(oa_shp_path: str, csv_paths: dict) -> gpd.GeoDataFrame:
    """전국 집계구 SHP에 SGIS long-format CSV들(연도,oa_cd,var,value)을 합쳐
    population/household/employment/business_count 컬럼을 만든다."""
    gdf = gpd.read_file(oa_shp_path)
    for col_name, path in csv_paths.items():
        df = pd.read_csv(path, header=None, names=["year", "oa_cd", "var", "value"], dtype={"oa_cd": str})
        agg = df.groupby("oa_cd")["value"].sum().rename(col_name)
        gdf = gdf.merge(agg, left_on="TOT_OA_CD", right_index=True, how="left")
        gdf[col_name] = gdf[col_name].fillna(0)
    return gdf


def zone_areal_weighted_sum(gdf: gpd.GeoDataFrame, zone_geojson_path: str, value_cols: list):
    with open(zone_geojson_path, encoding="utf-8") as f:
        zone = shape(json.load(f)["features"][0]["geometry"])
    zone_5179 = transform(lambda x, y: TRANSFORMER_4326_TO_5179.transform(x, y), zone)
    minx, miny, maxx, maxy = zone_5179.bounds
    candidates = gdf.cx[minx:maxx, miny:maxy]

    totals = {c: 0.0 for c in value_cols}
    for _, row in candidates.iterrows():
        geom = row.geometry if row.geometry.is_valid else row.geometry.buffer(0)
        inter = geom.intersection(zone_5179)
        if inter.is_empty or geom.area == 0:
            continue
        ratio = inter.area / geom.area
        for c in value_cols:
            totals[c] += row[c] * ratio
    return {c: round(v) for c, v in totals.items()}


def industry_share(gdf_with_industry_cols: gpd.GeoDataFrame, zone_geojson_path: str,
                    industry_cols: list, code_to_name: dict):
    raw = zone_areal_weighted_sum(gdf_with_industry_cols, zone_geojson_path, industry_cols)
    total = sum(raw.values())
    if total == 0:
        return {}
    return {code_to_name[code]: round(val / total * 100, 1) for code, val in raw.items()}


def station_buffer_stats(nodes_df: pd.DataFrame, gdf_population: gpd.GeoDataFrame, buffer_m: int = 750):
    """각 지하철역 중심 buffer_m 반경의 인구/종사자/사업체를 집계구 중심점
    KD-tree 매칭으로 계산해 nodes_df에 station_pop/emp/biz 컬럼을 추가한다.
    (03번 스크립트의 등시간권 집계 입력으로 사용)"""
    from scipy.spatial import cKDTree

    gdf_population["cx"] = gdf_population.geometry.centroid.x
    gdf_population["cy"] = gdf_population.geometry.centroid.y
    tree = cKDTree(gdf_population[["cx", "cy"]].to_numpy())

    pops, emps, bizs = [], [], []
    for x, y in nodes_df[["x_5179", "y_5179"]].to_numpy():
        idx = tree.query_ball_point([x, y], buffer_m)
        sub = gdf_population.iloc[idx]
        pops.append(sub["population"].sum())
        emps.append(sub["employment"].sum())
        bizs.append(sub["business_count"].sum())
    nodes_df["station_pop"] = pops
    nodes_df["station_emp"] = emps
    nodes_df["station_biz"] = bizs
    return nodes_df


def station_area_ratio(zone_geojson_path: str, station_lonlat: tuple, radius_list=(500, 1000)):
    """핵심역 중심 버퍼와 구역계 폴리곤의 교차 면적 비율(역세권 보조지표)"""
    with open(zone_geojson_path, encoding="utf-8") as f:
        zone = shape(json.load(f)["features"][0]["geometry"])
    zone_5179 = transform(lambda x, y: TRANSFORMER_4326_TO_5179.transform(x, y), zone)
    sx, sy = TRANSFORMER_4326_TO_5179.transform(*station_lonlat)
    out = {"station_distance_m": round(zone_5179.distance(Point(sx, sy)))}
    for r in radius_list:
        inter = zone_5179.intersection(Point(sx, sy).buffer(r))
        out[f"{r}m"] = round(inter.area / zone_5179.area * 100, 1) if zone_5179.area else 0.0
    return out


if __name__ == "__main__":
    print(__doc__)

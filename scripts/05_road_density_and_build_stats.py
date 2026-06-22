"""
05_road_density_and_build_stats.py
=====================================
보조지표(도로망 수준)와 모든 산출값을 합쳐 최종 data/stats.json을 만든다.

도로망 밀도(km/km^2)
  OSM road_network.geojson(LineString) 중 차도 등급(motorway~residential,
  living_street, *_link)만 골라 구역계 폴리곤을 50m 버퍼링한 영역과 교차한
  길이의 합을 구역계 면적(km^2)으로 나눈다. 보행자전용도로/계단/자전거도로는
  "버스/도보 접근성"이 아닌 "차량 통행 도로망 수준"을 보기 위해 제외했다.

이 스크립트는 01~04에서 만든 모든 dict를 받아 site/data/stats.json 구조
(판교테크노밸리 / 청라국제업무지구 두 키, 그 아래 지표들 + _meta 출처/방법 설명)
로 합치는 마지막 단계다. 실제 실행 시에는 01~04의 결과(json/dict)를 이
스크립트의 build_stats() 인자로 전달한다.
"""
import json
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform

TRANSFORMER_4326_TO_5179 = Transformer.from_crs("EPSG:4326", "EPSG:5179", always_xy=True)

VEHICLE_HIGHWAYS = {
    "motorway", "trunk", "primary", "secondary", "tertiary", "unclassified",
    "residential", "living_street", "motorway_link", "trunk_link",
    "primary_link", "secondary_link", "tertiary_link",
}


def road_density_km_per_km2(zone_geojson_path: str, road_geojson_path: str, buffer_m: int = 50) -> float:
    with open(zone_geojson_path, encoding="utf-8") as f:
        zone = shape(json.load(f)["features"][0]["geometry"])
    zone_5179 = transform(lambda x, y: TRANSFORMER_4326_TO_5179.transform(x, y), zone)
    zone_buffered = zone_5179.buffer(buffer_m)

    with open(road_geojson_path, encoding="utf-8") as f:
        roads = json.load(f)

    total_len_m = 0.0
    for feat in roads["features"]:
        if feat["geometry"]["type"] != "LineString":
            continue
        if feat["properties"].get("highway") not in VEHICLE_HIGHWAYS:
            continue
        geom_5179 = transform(lambda x, y: TRANSFORMER_4326_TO_5179.transform(x, y), shape(feat["geometry"]))
        total_len_m += geom_5179.intersection(zone_buffered).length

    area_km2 = zone_5179.area / 1e6
    return round((total_len_m / 1000) / area_km2, 1) if area_km2 else 0.0


def build_stats(pangyo_parts: dict, cheongna_parts: dict, meta: dict, out_path: str):
    """pangyo_parts / cheongna_parts: 02~04 스크립트 함수들의 반환 dict를
    모두 합친 것. 키가 충돌하지 않게 02_landuse_analysis, 03_transport_isochrone,
    04_socio_demographics의 결과를 차례로 update()해서 만든다."""
    stats = {
        "판교테크노밸리": pangyo_parts,
        "청라국제업무지구": cheongna_parts,
        "_meta": meta,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    print(f"stats.json 저장 완료 -> {out_path}")


if __name__ == "__main__":
    print(__doc__)

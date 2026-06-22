// ===================== Leaflet 아이콘 경로 보정 (file:// 환경 대응) =====================
L.Icon.Default.prototype.options.imagePath = 'vendor/images/';

// ===================== VWorld API =====================
// VWorld Open API 키. 발급: https://www.vworld.kr/dev/v4dv_apikey2_s001.do
// 배포 도메인을 키 발급 시 등록해야 타일이 정상 노출됩니다(미등록 시 워터마크/차단 이미지 표시).
const VWORLD_API_KEY = 'A6BCB358-3894-30C7-BFBE-5DE352C1D200';

// ===================== 전역 상태 =====================
let stats = null;
let zoneData = {pangyo:null, cheongna:null};
let landuseData = {pangyo:null, cheongna:null};
let roadData = {pangyo:null, cheongna:null};
let isoData = null;
let isoStationData = null;
let curveData = null;

let maps = {pangyo:null, cheongna:null};
let layers = {
  pangyo:{zone:null, landuse:null, road:null, iso:null, selected:null},
  cheongna:{zone:null, landuse:null, road:null, iso:null, selected:null}
};

const STATION_COORD = {
  pangyo: [37.39468, 127.11130],
  cheongna: [37.55649, 126.62465]
};

// 토지이용 blocktype -> 그룹/색상 매핑
const BLOCKTYPE_GROUP = {
  '업무시설':'업무', '업무시설기타':'업무', '도시지원시설용지':'업무',
  '중심상업':'상업', '근린상업':'상업', '상업시설':'상업', '투자유치용지':'업무',
  '복합시설용지기타':'복합', '주상복합':'복합',
  '아파트':'주거', '단독주택':'주거', '연립':'주거', '공동주택':'주거',
  '근린공원':'공원녹지', '어린이공원':'공원녹지', '완충녹지':'공원녹지', '경관녹지':'공원녹지', '역사공원':'공원녹지',
  '도로':'도로광장', '보행자전용도로':'도로광장', '일반광장':'도로광장', '교통광장':'도로광장', '주차장':'도로광장',
};
const GROUP_COLOR = {
  '업무':'#2f6fed', '상업':'#e0593e', '복합':'#caa53d',
  '주거':'#9aa3af', '공원녹지':'#6fae6f', '도로광장':'#c9c4b3', '기타':'#dedad0'
};
function groupOf(blocktype){ return BLOCKTYPE_GROUP[blocktype] || '기타'; }
function colorOf(blocktype){ return GROUP_COLOR[groupOf(blocktype)]; }

// ===================== 데이터 로드 =====================
async function loadAll(){
  // file://로 직접 열어도 작동하도록, fetch 대신 인라인 임베드 데이터(data_embedded.js)를 사용합니다.
  stats = EMBEDDED_DATA.stats;
  zoneData.pangyo = EMBEDDED_DATA.pangyoZone;
  zoneData.cheongna = EMBEDDED_DATA.cheongnaZone;
  landuseData.pangyo = EMBEDDED_DATA.pangyoLanduse;
  landuseData.cheongna = EMBEDDED_DATA.cheongnaLanduse;
  roadData.pangyo = EMBEDDED_DATA.pangyoRoad;
  roadData.cheongna = EMBEDDED_DATA.cheongnaRoad;
  isoData = EMBEDDED_DATA.isoPolygons;
  isoStationData = EMBEDDED_DATA.isoStations;
  curveData = EMBEDDED_DATA.accCurve;

  renderKPI();
  // 막대 채움 애니메이션이 실제로 보이도록 한 프레임 늦춰서 다시 적용
  requestAnimationFrame(()=> requestAnimationFrame(renderKPI));
  initMaps();
  initCharts();
}

// ===================== KPI 카드 렌더링 (stats.json 동적 반영) =====================
function renderKPI(){
  const p = stats['판교테크노밸리'];
  const c = stats['청라국제업무지구'];

  function setBar(barId, valId, pVal, cVal, isPangyo, fmt){
    const max = Math.max(pVal, cVal, 1);
    const pct = (isPangyo ? pVal : cVal) / max * 100;
    document.getElementById(barId).style.width = pct.toFixed(1) + '%';
    document.getElementById(valId).textContent = fmt(isPangyo ? pVal : cVal);
  }
  function fmtInt(n){ return Math.round(n).toLocaleString('ko-KR'); }
  function fmtPct(n){ return n.toFixed(1) + '%'; }

  // 1) 구역 내 종사자수
  setBar('kpiBarEmpPangyo','kpiEmpPangyo', p.employment, c.employment, true, v=>fmtInt(v)+'명');
  setBar('kpiBarEmpCheongna','kpiEmpCheongna', p.employment, c.employment, false, v=>fmtInt(v)+'명');
  document.getElementById('kpiGapEmp').textContent =
    (p.employment>0 && c.employment>0) ? `${(Math.max(p.employment,c.employment)/Math.min(p.employment,c.employment)).toFixed(1)}배 격차` : '비교 불가';

  // 2) 사업체수
  setBar('kpiBarBizPangyo','kpiBizPangyo', p.business_count, c.business_count, true, v=>fmtInt(v)+'개');
  setBar('kpiBarBizCheongna','kpiBizCheongna', p.business_count, c.business_count, false, v=>fmtInt(v)+'개');
  document.getElementById('kpiGapBiz').textContent =
    (p.business_count>0 && c.business_count>0) ? `${(Math.max(p.business_count,c.business_count)/Math.min(p.business_count,c.business_count)).toFixed(1)}배 격차` : '비교 불가';

  // 3) 30분 등시간권 종사자
  const p30 = p.isochrone['30min'].employment, c30 = c.isochrone['30min'].employment;
  setBar('kpiBarIsoPangyo','kpiIsoPangyo', p30, c30, true, v=>(v/10000).toFixed(0)+'만명');
  setBar('kpiBarIsoCheongna','kpiIsoCheongna', p30, c30, false, v=>(v/10000).toFixed(0)+'만명');
  document.getElementById('kpiGapIso').textContent = `${(Math.max(p30,c30)/Math.min(p30,c30)).toFixed(1)}배 격차`;

  // 4) 토지이용 분석가능 비율 (구역계 면적 대비 폴리곤 분석 가능 면적)
  setBar('kpiBarLanduPangyo','kpiLanduPangyo', p.landuse_analyzed_pct, c.landuse_analyzed_pct, true, v=>fmtPct(v));
  setBar('kpiBarLanduCheongna','kpiLanduCheongna', p.landuse_analyzed_pct, c.landuse_analyzed_pct, false, v=>fmtPct(v));

  // 5) 직주비
  setBar('kpiBarJhPangyo','kpiJhPangyo', p.jobs_housing_ratio, c.jobs_housing_ratio, true, v=>v.toFixed(2));
  setBar('kpiBarJhCheongna','kpiJhCheongna', p.jobs_housing_ratio, c.jobs_housing_ratio, false, v=>v.toFixed(2));

  // 6) 토지이용 혼합도(LUM)
  setBar('kpiBarLumPangyo','kpiLumPangyo', p.landuse_mix_lum, c.landuse_mix_lum, true, v=>v.toFixed(3));
  setBar('kpiBarLumCheongna','kpiLumCheongna', p.landuse_mix_lum, c.landuse_mix_lum, false, v=>v.toFixed(3));

  // 7) 핵심역 1km 역세권 포함비율
  const p1k = p.station_area_ratio_pct['1000m'], c1k = c.station_area_ratio_pct['1000m'];
  setBar('kpiBarStaPangyo','kpiStaPangyo', p1k, c1k, true, v=>fmtPct(v));
  setBar('kpiBarStaCheongna','kpiStaCheongna', p1k, c1k, false, v=>fmtPct(v));
  document.getElementById('kpiGapSta').textContent =
    `핵심역에서 구역계까지 최단거리: 판교 ${p.station_distance_m}m / 청라 ${c.station_distance_m}m`;

  // 7-1) 차도 도로망 밀도
  setBar('kpiBarRoadPangyo','kpiRoadPangyo', p.road_density_km_per_km2, c.road_density_km_per_km2, true, v=>v.toFixed(1));
  setBar('kpiBarRoadCheongna','kpiRoadCheongna', p.road_density_km_per_km2, c.road_density_km_per_km2, false, v=>v.toFixed(1));
  document.getElementById('kpiGapRoad').textContent =
    `${(Math.max(p.road_density_km_per_km2,c.road_density_km_per_km2)/Math.min(p.road_density_km_per_km2,c.road_density_km_per_km2)).toFixed(1)}배 격차 (OSM 차도 등급 기준)`;

  // 7-2) 평균 용적률
  setBar('kpiBarFarPangyo','kpiFarPangyo', p.building_avg_far_pct, c.building_avg_far_pct, true, v=>v.toFixed(0)+'%');
  setBar('kpiBarFarCheongna','kpiFarCheongna', p.building_avg_far_pct, c.building_avg_far_pct, false, v=>v.toFixed(0)+'%');

  // 7-3) 필지 중 건물보유비율
  setBar('kpiBarParcelPangyo','kpiParcelPangyo', p.building_parcel_ratio_pct, c.building_parcel_ratio_pct, true, v=>v.toFixed(1)+'%');
  setBar('kpiBarParcelCheongna','kpiParcelCheongna', p.building_parcel_ratio_pct, c.building_parcel_ratio_pct, false, v=>v.toFixed(1)+'%');
  document.getElementById('kpiGapParcel').textContent =
    `판교 ${p.building_parcel_ratio_pct}% vs 청라 ${c.building_parcel_ratio_pct}% — 구역계 내 전체 필지 중 건물이 실제로 들어선 필지 비율`;

  // 7-4) 가구수 / 평균가구원수
  setBar('kpiBarHhPangyo','kpiHhPangyo', p.household_count, c.household_count, true, v=>fmtInt(v)+'가구 ('+p.avg_household_size+'명/가구)');
  setBar('kpiBarHhCheongna','kpiHhCheongna', p.household_count, c.household_count, false, v=>fmtInt(v)+'가구 ('+c.avg_household_size+'명/가구)');
}


function initMaps(){
  // 초기 중심은 임시값(타일 로드용); 데이터 로드 후 구역계 경계(fitBounds)로 재조정함
  maps.pangyo = L.map('mapPangyo', {scrollWheelZoom:false}).setView(STATION_COORD.pangyo, 15);
  maps.cheongna = L.map('mapCheongna', {scrollWheelZoom:false}).setView(STATION_COORD.cheongna, 15);

  for(const key of ['pangyo','cheongna']){
    // VWorld Open API 베이스 지도 (Base 맵, 일반 지도)
    // key 발급: https://www.vworld.kr/dev/v4dv_apikey2_s001.do (domain 등록 필요)
    L.tileLayer('https://api.vworld.kr/req/wmts/1.0.0/' + VWORLD_API_KEY + '/Base/{z}/{y}/{x}.png', {
      maxZoom:19, minZoom:6,
      attribution:'&copy; VWorld(국토교통부 국토지리정보원)'
    }).addTo(maps[key]);

    drawZone(key);
    drawLanduse(key);
    drawRoad(key);
    layers[key].zone.bringToFront();
  }
}

function drawZone(key){
  const data = zoneData[key];
  // 새 구역계(재검증 완료)를 또렷하게 강조: 두꺼운 실선 + 진한 채움 + 외곽 글로우
  const color = key==='pangyo' ? '#7b4fe0' : '#0f9b8e';
  // 글로우 효과용 외곽 레이어(더 두껍고 옅게) — 클릭 통과
  L.geoJSON(data, {
    style:{color:'#ffffff', weight:8, opacity:0.9, fillOpacity:0},
    interactive:false
  }).addTo(maps[key]);
  // 구역계 채움 레이어 — interactive:false로 클릭이 아래 토지이용 필지로 그대로 전달되게 함
  layers[key].zone = L.geoJSON(data, {
    style:{color:color, weight:4, opacity:1, fillColor:color, fillOpacity:0.28},
    interactive:false
  }).addTo(maps[key]).bringToFront();

  // 사이트 첫 진입 시 역 좌표가 아니라 '내가 설정한 구역계'를 중심으로 지도가 보이도록
  // 약간의 padding을 두고 경계에 맞춤
  maps[key].fitBounds(layers[key].zone.getBounds(), {padding:[24,24]});
}

function drawLanduse(key){
  const data = landuseData[key];
  layers[key].landuse = L.geoJSON(data, {
    style: f => ({
      color:'#88836f', weight:0.4,
      fillColor: colorOf(f.properties.blocktype),
      fillOpacity:0.55
    }),
    onEachFeature: (f, layer) => {
      layer.on('click', () => {
        showParcelInfo(f, key);
        highlightParcel(f, key);
      });
      layer.on('mouseover', () => layer.setStyle({weight:2.4, color:'#1a1a1a', fillOpacity:0.78}));
      layer.on('mouseout', () => layer.setStyle({weight:0.4, color:'#88836f', fillOpacity:0.55}));
    }
  }).addTo(maps[key]);
}

// 클릭한 필지를 지도 위에 굵은 노란 테두리로 강조 표시
function highlightParcel(feature, key){
  if(layers[key].selected){
    maps[key].removeLayer(layers[key].selected);
    layers[key].selected = null;
  }
  const highlight = L.geoJSON(feature, {
    style:{color:'#ffd400', weight:4, opacity:1, fillOpacity:0, dashArray:'2 0'},
    interactive:false
  }).addTo(maps[key]);
  highlight.bringToFront();
  layers[key].selected = highlight;
}

function drawRoad(key){
  const data = roadData[key];
  layers[key].road = L.geoJSON(data, {
    style:{color:'#777', weight:1, opacity:0.6}
  });
  // 기본 비활성
}

function drawIso(key){
  const stationName = key==='pangyo' ? '판교역' : '청라국제도시역';
  const cutoffIdx = document.getElementById('isoSlider').value;
  const cutoffLabel = cutoffIdx==='0' ? '30min' : '60min';

  if(layers[key].iso){ maps[key].removeLayer(layers[key].iso); layers[key].iso = null; }

  const feats = isoStationData.features.filter(
    f => f.properties.origin===stationName && f.properties.cutoff===cutoffLabel
  );
  if(feats.length === 0) return;

  const color = key==='pangyo' ? '#2f6fed' : '#e0593e';
  const group = L.geoJSON({type:'FeatureCollection', features:feats}, {
    pointToLayer: (f, latlng) => L.circleMarker(latlng, {
      radius: 4, color: color, weight: 1, fillColor: color, fillOpacity: 0.75
    }),
    onEachFeature: (f, layer) => {
      layer.bindTooltip(`${f.properties.statnm} (${f.properties.linenm})<br>${f.properties.time_min}분`, {sticky:true});
    }
  });
  layers[key].iso = group;

  if(document.getElementById('layerIso').checked){
    group.addTo(maps[key]);
    // 등시간권을 켜면 해당 영역(도달 역 전체)이 다 보이도록 잠시 줌아웃
    maps[key].fitBounds(group.getBounds(), {padding:[20,20]});
  }
}

function showParcelInfo(feature, key){
  const panel = document.getElementById('parcelInfo');
  panel.classList.add('has-data');
  const p = feature.properties;
  const regionLabel = key==='pangyo' ? '판교테크노밸리' : '청라국제업무지구';
  const hasBuilding = p.floor_area_m2 != null;
  panel.innerHTML = `
    <h3>선택한 필지 — ${regionLabel}</h3>
    <div class="parcel-grid">
      <div class="parcel-field"><span class="pf-label">주용도(용도지역)</span><span class="pf-val">${p.blocktype || '-'}</span></div>
      <div class="parcel-field"><span class="pf-label">용도구분</span><span class="pf-val">${groupOf(p.blocktype)}</span></div>
      <div class="parcel-field"><span class="pf-label">사업지구명</span><span class="pf-val">${p.zonename || '-'}</span></div>
      <div class="parcel-field"><span class="pf-label">건축물 주용도</span><span class="pf-val">${hasBuilding ? p.building_main_use : '건축물 정보 없음'}</span></div>
      <div class="parcel-field"><span class="pf-label">연면적</span><span class="pf-val">${hasBuilding ? p.floor_area_m2.toLocaleString('ko-KR')+' ㎡' : '-'}</span></div>
      <div class="parcel-field"><span class="pf-label">용적률</span><span class="pf-val">${(hasBuilding && p.far_pct!=null) ? p.far_pct+'%' : '-'}</span></div>
    </div>
    ${!hasBuilding ? '<p class="parcel-note">이 필지는 건축물대장(연속지적도 PNU 매칭) 정보가 없는 필지입니다 — 도로·공원·미착공 부지 등일 수 있습니다.</p>' : ''}
  `;
}

// ===================== 레이어 토글 =====================
document.addEventListener('DOMContentLoaded', () => {
  document.getElementById('layerZone').addEventListener('change', e=>{
    toggleLayer('zone', e.target.checked);
  });
  document.getElementById('layerLanduse').addEventListener('change', e=>{
    toggleLayer('landuse', e.target.checked);
  });
  document.getElementById('layerRoad').addEventListener('change', e=>{
    toggleLayer('road', e.target.checked);
  });
  document.getElementById('layerIso').addEventListener('change', e=>{
    document.getElementById('isoControl').style.display = e.target.checked ? 'flex' : 'none';
    if(e.target.checked){
      drawIso('pangyo'); drawIso('cheongna');
    } else {
      if(layers.pangyo.iso) maps.pangyo.removeLayer(layers.pangyo.iso);
      if(layers.cheongna.iso) maps.cheongna.removeLayer(layers.cheongna.iso);
      // 등시간권 끄면 원래 구역계 중심 화면으로 복귀
      maps.pangyo.fitBounds(layers.pangyo.zone.getBounds(), {padding:[24,24]});
      maps.cheongna.fitBounds(layers.cheongna.zone.getBounds(), {padding:[24,24]});
    }
  });
  document.getElementById('isoSlider').addEventListener('input', e=>{
    document.getElementById('isoLabel').textContent = e.target.value==='0' ? '30분' : '60분';
    updateIsoStatsLabel();
    drawIso('pangyo'); drawIso('cheongna');
  });

  document.getElementById('regionToggle').addEventListener('click', e=>{
    if(!e.target.classList.contains('toggle-btn')) return;
    document.querySelectorAll('.toggle-btn').forEach(b=>b.classList.remove('active'));
    e.target.classList.add('active');
    const mode = e.target.dataset.mode;
    const grid = document.getElementById('mapGrid');
    const paneA = document.getElementById('paneA');
    const paneB = document.getElementById('paneB');
    if(mode==='compare'){
      grid.style.gridTemplateColumns = '1fr 1fr';
      paneA.style.display='block'; paneB.style.display='block';
    } else if(mode==='pangyo'){
      grid.style.gridTemplateColumns = '1fr';
      paneA.style.display='block'; paneB.style.display='none';
    } else {
      grid.style.gridTemplateColumns = '1fr';
      paneA.style.display='none'; paneB.style.display='block';
    }
    setTimeout(()=>{ maps.pangyo && maps.pangyo.invalidateSize(); maps.cheongna && maps.cheongna.invalidateSize(); }, 200);
  });

  loadAll();
});

function toggleLayer(name, on){
  for(const key of ['pangyo','cheongna']){
    const layer = layers[key][name];
    if(!layer) continue;
    if(on){ layer.addTo(maps[key]); } else { maps[key].removeLayer(layer); }
  }
}

function updateIsoStatsLabel(){
  // placeholder for future dynamic stat display sync if needed
}

// ===================== 차트 =====================
function initCharts(){
  const navy = '#142b4f';
  const pangyoColor = '#2f6fed';
  const cheongnaColor = '#e0593e';

  // 1. 토지이용 구성비 — 구역계(업무·상업기능 클러스터) 내부 기준
  const groupLabels = ['업무','상업','복합','주거','공원녹지','도로광장','기타'];
  const pShare = stats['판교테크노밸리'].landuse_group_share;
  const cShare = stats['청라국제업무지구'].landuse_group_share;
  new Chart(document.getElementById('landuseChart'), {
    type:'bar',
    data:{
      labels: groupLabels,
      datasets:[
        {label:'판교', data: groupLabels.map(g=>pShare[g]), backgroundColor:pangyoColor},
        {label:'청라', data: groupLabels.map(g=>cShare[g]), backgroundColor:cheongnaColor},
      ]
    },
    options:{
      responsive:true, maintainAspectRatio:false,
      scales:{ y:{ ticks:{callback:v=>v+'%'}, max:100 } },
      plugins:{ legend:{position:'bottom', labels:{boxWidth:12,font:{size:11}}} }
    }
  });

  // 1-0. 업종(산업분류) 구성비 — 상위 업종만 비교
  const pInd = stats['판교테크노밸리'].industry_share_pct;
  const cInd = stats['청라국제업무지구'].industry_share_pct;
  const allIndustries = new Set([...Object.keys(pInd), ...Object.keys(cInd)]);
  const industrySorted = [...allIndustries].sort((a,b)=> (Math.max(pInd[b]||0,cInd[b]||0)) - (Math.max(pInd[a]||0,cInd[a]||0)) );
  const topIndustries = industrySorted.slice(0,6);
  new Chart(document.getElementById('industryChart'), {
    type:'bar',
    data:{
      labels: topIndustries,
      datasets:[
        {label:'판교', data: topIndustries.map(g=>pInd[g]||0), backgroundColor:pangyoColor},
        {label:'청라', data: topIndustries.map(g=>cInd[g]||0), backgroundColor:cheongnaColor},
      ]
    },
    options:{
      indexAxis:'y',
      responsive:true, maintainAspectRatio:false,
      scales:{ x:{ ticks:{callback:v=>v+'%'} } },
      plugins:{ legend:{position:'bottom', labels:{boxWidth:12,font:{size:11}}} }
    }
  });

  // 1-1. 건축물 주용도 구성비 — 연면적 기준 (건축물대장×연속지적도 PNU매칭)
  const buildGroupLabels = ['업무','주거','교육연구','상업','근생','기타'];
  const pBuild = stats['판교테크노밸리'].building_use_share;
  const cBuild = stats['청라국제업무지구'].building_use_share;
  new Chart(document.getElementById('buildingUseChart'), {
    type:'bar',
    data:{
      labels: buildGroupLabels,
      datasets:[
        {label:'판교', data: buildGroupLabels.map(g=>pBuild[g]||0), backgroundColor:pangyoColor},
        {label:'청라', data: buildGroupLabels.map(g=>cBuild[g]||0), backgroundColor:cheongnaColor},
      ]
    },
    options:{
      responsive:true, maintainAspectRatio:false,
      scales:{ y:{ ticks:{callback:v=>v+'%'}, max:100 } },
      plugins:{ legend:{position:'bottom', labels:{boxWidth:12,font:{size:11}}} }
    }
  });

  // 2. 누적 접근성 곡선
  const curve = curveData || {pangyo:[], cheongna:[]};  new Chart(document.getElementById('curveChart'), {
    type:'line',
    data:{
      labels: (curve.pangyo||[]).map(d=>d.t+'분'),
      datasets:[
        {label:'판교 종사자', data:(curve.pangyo||[]).map(d=>d.employment), borderColor:pangyoColor, backgroundColor:pangyoColor, tension:0.3},
        {label:'청라 종사자', data:(curve.cheongna||[]).map(d=>d.employment), borderColor:cheongnaColor, backgroundColor:cheongnaColor, tension:0.3},
      ]
    },
    options:{
      responsive:true, maintainAspectRatio:false,
      scales:{ y:{ ticks:{callback:v=>(v/10000).toFixed(0)+'만'} } },
      plugins:{ legend:{position:'bottom', labels:{boxWidth:12,font:{size:11}}} }
    }
  });

  // 3. 핵심거점 도달시간
  const dests = Object.keys(stats['판교테크노밸리'].travel_time_min);
  new Chart(document.getElementById('destChart'), {
    type:'bar',
    data:{
      labels: dests,
      datasets:[
        {label:'판교', data: dests.map(d=>stats['판교테크노밸리'].travel_time_min[d]), backgroundColor:pangyoColor, maxBarThickness:18, categoryPercentage:0.6, barPercentage:0.85},
        {label:'청라', data: dests.map(d=>stats['청라국제업무지구'].travel_time_min[d]), backgroundColor:cheongnaColor, maxBarThickness:18, categoryPercentage:0.6, barPercentage:0.85},
      ]
    },
    options:{
      indexAxis:'y',
      responsive:true, maintainAspectRatio:false,
      layout:{ padding:{ right:8 } },
      scales:{ x:{ ticks:{callback:v=>v+'분'} } },
      plugins:{ legend:{position:'bottom', labels:{boxWidth:12,font:{size:11}}} }
    }
  });

  // 4. 등시간권 30/60분 막대
  const p30 = stats['판교테크노밸리'].isochrone['30min'];
  const p60 = stats['판교테크노밸리'].isochrone['60min'];
  const c30 = stats['청라국제업무지구'].isochrone['30min'];
  const c60 = stats['청라국제업무지구'].isochrone['60min'];
  new Chart(document.getElementById('isoBarChart'), {
    type:'bar',
    data:{
      labels:['30분 종사자','60분 종사자','30분 인구','60분 인구'],
      datasets:[
        {label:'판교', data:[p30.employment,p60.employment,p30.population,p60.population], backgroundColor:pangyoColor},
        {label:'청라', data:[c30.employment,c60.employment,c30.population,c60.population], backgroundColor:cheongnaColor},
      ]
    },
    options:{
      responsive:true, maintainAspectRatio:false,
      scales:{ y:{ ticks:{callback:v=>(v/10000).toFixed(0)+'만'} } },
      plugins:{ legend:{position:'bottom', labels:{boxWidth:12,font:{size:11}}} }
    }
  });
}

// (참고) 면적 비율은 stats.json에 사전 계산되어 저장됨 — 구역계(EPSG:5179) 기준 정밀 계산 후 반영

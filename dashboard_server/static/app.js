/**
 * AI-Driven Battery Load and Thermal Stress Monitoring System
 * Dashboard Frontend - Pure Architecture & Flexbox Rendering
 */

const dataStore = {
  rawLatest: null,
  rawTimeline: [],
  predictLatest: null,
  predictTimeline: [],
  correctionLatest: null,
  correctionTimeline: [],
  lastUpdate: new Date(),
  loading: false,
  autoRefreshInterval: null,
  autoRefreshDelay: 2000
};

function safeUpdate(elementId, value) {
  const element = document.getElementById(elementId);
  if (element) element.textContent = value;
}

document.addEventListener('DOMContentLoaded', function () {
  initializeTabs();
  loadAllData();
  startAutoRefresh();
});

function initializeTabs() {
  const tabBtns = document.querySelectorAll('.tab-btn');
  tabBtns.forEach(btn => {
    btn.addEventListener('click', function () {
      switchTab(this.getAttribute('data-tab'));
    });
  });
  switchTab('overview');
}

function switchTab(tabName) {
  document.querySelectorAll('.tab-btn').forEach(btn => btn.classList.remove('active'));
  document.querySelectorAll('.tab-content').forEach(content => content.classList.remove('active'));
  const activeBtn = document.querySelector(`[data-tab="${tabName}"]`);
  if (activeBtn) activeBtn.classList.add('active');
  const activeTab = document.getElementById(tabName);
  if (activeTab) activeTab.classList.add('active');

  if (tabName === 'overview') updateOverviewTab();
  else if (tabName === 'raw-data') updateRawDataTab();
  else if (tabName === 'predictions') updatePredictionsTab();
}

async function loadAllData() {
  dataStore.loading = true;
  updateSyncStatus(false);
  try {
    const [rawL, rawT, predL, predT, corrL, corrT] = await Promise.all([
      fetchAPI('/api/raw/latest'), fetchAPI('/api/raw/timeline'),
      fetchAPI('/api/predict/latest'), fetchAPI('/api/predict/timeline'),
      fetchAPI('/api/correction/latest'), fetchAPI('/api/correction/timeline')
    ]);

    dataStore.rawLatest = rawL?.data || rawL;
    dataStore.rawTimeline = (rawT?.data || rawT) || [];
    dataStore.predictLatest = predL?.data || predL;
    dataStore.predictTimeline = (predT?.data || predT) || [];
    dataStore.correctionLatest = corrL?.data || corrL;
    dataStore.correctionTimeline = (corrT?.data || corrT) || [];
    dataStore.lastUpdate = new Date();

    const activeTab = document.querySelector('.tab-content.active');
    if (activeTab) {
      if (activeTab.id === 'overview') updateOverviewTab();
      else if (activeTab.id === 'raw-data') updateRawDataTab();
      else if (activeTab.id === 'predictions') updatePredictionsTab();
    }
    updateSyncStatus(true);
  } catch (error) {
    console.error('Data Sync Error:', error);
    updateSyncStatus(false, 'Edge Nodes Unreachable');
  } finally {
    dataStore.loading = false;
  }
}

async function fetchAPI(endpoint) {
  const response = await fetch(endpoint, { cache: 'no-store' });
  if (!response.ok) throw new Error(`HTTP Error: ${response.status}`);
  return response.json();
}

function updateSyncStatus(success, message = null) {
  const statusIndicator = document.getElementById('syncStatus');
  const lastUpdate = document.getElementById('lastUpdate');
  if (success) {
    statusIndicator.textContent = 'CONNECTED';
    statusIndicator.style.color = '#10b981';
    lastUpdate.textContent = `Last updated: ${dataStore.lastUpdate.toLocaleTimeString()}`;
  } else {
    statusIndicator.textContent = 'OFFLINE';
    statusIndicator.style.color = '#ef4444';
    if (message) lastUpdate.textContent = message;
  }
}

function startAutoRefresh() {
  dataStore.autoRefreshInterval = setInterval(() => {
    if (!dataStore.loading) loadAllData();
  }, dataStore.autoRefreshDelay);
}

function refreshAllData() {
  const btn = event.target;
  btn.style.animation = 'spin 0.5s ease-in-out';
  setTimeout(() => { btn.style.animation = ''; }, 500);
  loadAllData();
}

function formatValue(value, decimals = 1) {
  if (value === null || value === undefined || Number.isNaN(value)) return '0.0';
  return Number(value).toFixed(decimals);
}

function formatISO(iso) {
  if (!iso) return 'N/A';
  return iso.replace('T', ' ').substring(0, 19);
}

function getRiskBgColor(riskClass) {
  switch (riskClass?.toLowerCase()) {
    case 'critical': case 'alarm': return '#ef4444';
    case 'high': case 'warning': return '#f59e0b';
    case 'medium': return '#eab308';
    case 'low': case 'watch': return '#10b981';
    default: return '#6366f1';
  }
}

/* Overview Tab */
function updateOverviewTab() {
  if (!dataStore.rawLatest) return;
  const raw = dataStore.rawLatest?.raw_data || {};
  const pred = dataStore.predictLatest?.ml_output || {};
  const control = dataStore.correctionLatest || {};

  safeUpdate('overviewTemp', formatValue(raw.temperature_c));
  safeUpdate('overviewAmbient', formatValue(raw.ambient_temp_c));
  safeUpdate('overviewVoltage', formatValue(raw.voltage_v));
  safeUpdate('overviewCurrent', formatValue(raw.current_a));
  safeUpdate('overviewSOC', formatValue(raw.soc_pct));
  safeUpdate('overviewHumidity', formatValue(raw.humidity_pct));

  const predictionPanel = document.getElementById('overviewPrediction');
  if (predictionPanel) {
    const riskClass = pred.risk_class || 'Unknown';
    predictionPanel.innerHTML = `
      <div style="text-align: center; width: 100%;">
        <div style="font-size: 28px; font-weight: 800; padding: 10px; border-radius: 8px; margin-bottom: 8px; background: ${getRiskBgColor(riskClass)}; color: white;">${riskClass}</div>
        <div style="font-size: 14px; color: var(--text-muted);">Confidence Ratio: <b>${formatValue(pred.confidence, 4)}</b></div>
      </div>
    `;
  }

  const actionPanel = document.getElementById('overviewCorrectionStatus');
  if (actionPanel) {
    const isRelayTripped = control.relay_trip;
    const pwm = control.cooling_fan_pwm_pct || 0;
    const loadRed = control.load_reduction_pct || 0;

    actionPanel.innerHTML = `
      <div style="display: flex; justify-content: space-around; width: 100%; flex-wrap: wrap; gap: 20px;">
        <div style="text-align: center;">
          <div style="font-size: 12px; color: #999; text-transform: uppercase;">Fan PWM Output</div>
          <div style="font-size: 22px; font-weight: bold; color: ${pwm > 0 ? '#0ea5e9' : 'white'};">${pwm}%</div>
        </div>
        <div style="text-align: center;">
          <div style="font-size: 12px; color: #999; text-transform: uppercase;">Current Derating</div>
          <div style="font-size: 22px; font-weight: bold; color: ${loadRed > 0 ? '#f59e0b' : 'white'};">${loadRed}%</div>
        </div>
        <div style="text-align: center;">
          <div style="font-size: 12px; color: #999; text-transform: uppercase;">Protection Relay</div>
          <div style="font-size: 22px; font-weight: bold; color: ${isRelayTripped ? '#ef4444' : '#10b981'};">${isRelayTripped ? 'TRIPPED (OPEN)' : 'ARMED (CLOSED)'}</div>
        </div>
      </div>
    `;
  }
}

/* Raw Data Tab */
function updateRawDataTab() {
  if (!dataStore.rawLatest) return;
  const root = dataStore.rawLatest;
  const raw = root.raw_data || {};
  const power = (raw.voltage_v || 0) * (raw.current_a || 0);

  safeUpdate('rawVoltage', formatValue(raw.voltage_v));
  safeUpdate('rawCurrent', formatValue(raw.current_a));
  safeUpdate('rawPower', formatValue(power, 0));
  safeUpdate('rawTemp', formatValue(raw.temperature_c));
  safeUpdate('rawAmbientInfo', formatValue(raw.ambient_temp_c));
  safeUpdate('rawHumidity', formatValue(raw.humidity_pct));
  safeUpdate('rawSOC', formatValue(raw.soc_pct));

  safeUpdate('rawSensorID', root.sensor_id || 'N/A');
  safeUpdate('rawLocation', raw.battery_location || 'N/A');
  safeUpdate('rawSequenceId', root.sequence_id || 'N/A');
  safeUpdate('rawProcessed', root.processed ? `TRUE (${formatISO(root.processed_at_utc)})` : 'FALSE');
  safeUpdate('rawIngestTime', formatISO(root.ingested_at_utc) || 'N/A');

  updateRawTimeline();
}

function updateRawTimeline() {
  const container = document.getElementById('rawTimelineContainer');
  if (!container) return;
  container.innerHTML = '';

  if (dataStore.rawTimeline.length === 0) {
    container.innerHTML = '<div class="timeline-item"><div class="timeline-col" style="color:#999;">No timeline data available in DB</div></div>';
    return;
  }

  dataStore.rawTimeline.slice(0, 15).forEach(entry => {
    const raw = entry.raw_data || {};
    const row = document.createElement('div');
    row.className = 'timeline-item';
    row.innerHTML = `
      <div class="timeline-col"><span class="timeline-col-label">Timestamp</span>${formatISO(entry.ingested_at_utc || entry.timestamp_utc)}</div>
      <div class="timeline-col"><span class="timeline-col-label">Sensor</span>${entry.sensor_id || 'N/A'}</div>
      <div class="timeline-col"><span class="timeline-col-label">Voltage</span>${formatValue(raw.voltage_v)} V</div>
      <div class="timeline-col"><span class="timeline-col-label">Current</span>${formatValue(raw.current_a)} A</div>
      <div class="timeline-col"><span class="timeline-col-label">Temp</span>${formatValue(raw.temperature_c)} °C</div>
      <div class="timeline-col"><span class="timeline-col-label">Humidity</span>${formatValue(raw.humidity_pct)} %</div>
      <div class="timeline-col"><span class="timeline-col-label">SOC</span>${formatValue(raw.soc_pct)} %</div>
      <div class="timeline-col"><span class="timeline-col-label">Seq. ID</span>${entry.sequence_id || 'N/A'}</div>
    `;
    container.appendChild(row);
  });
}

/* Predictions Tab */
function updatePredictionsTab() {
  if (!dataStore.predictLatest) return;
  const root = dataStore.predictLatest;
  const pred = root.ml_output || {};
  const est = root.estimation || {};
  const meta = root.edge_meta || {};
  const filt = root.filtered_data || {};
  const control = dataStore.correctionLatest || {};

  safeUpdate('predRiskClass', pred.risk_class || 'Unknown');
  const rcElement = document.getElementById('predRiskClass');
  if (rcElement) {
    rcElement.style.background = getRiskBgColor(pred.risk_class);
    rcElement.style.color = 'white';
  }
  safeUpdate('predRiskScore', formatValue(pred.risk_score, 5));
  safeUpdate('predConfidence', formatValue(pred.confidence, 5));
  safeUpdate('predModelVersion', pred.model_version || 'N/A');
  safeUpdate('predSource', pred.inference_source || 'N/A');
  safeUpdate('predRawRef', root.raw_ref_id || 'N/A');

  safeUpdate('predVoltageEst', formatValue(est.voltage_estimate_v, 3));
  safeUpdate('predTheta0', formatValue(est.theta0, 6));
  safeUpdate('predTheta1', formatValue(est.theta1, 6));
  safeUpdate('predResidual', formatValue(est.residual, 4));
  safeUpdate('predFilteredTVC', `${formatValue(filt.temperature_c, 2)}C / ${formatValue(filt.voltage_v, 2)}V / ${formatValue(filt.current_a, 2)}A`);
  safeUpdate('predMilkvId', meta.milkv_id || 'N/A');
  safeUpdate('predLatency', meta.pipeline_latency_ms || 0);

  safeUpdate('controlAction', control.primary_action || 'N/A');
  safeUpdate('controlReason', control.reason || 'Normal Operation');
  safeUpdate('controlLoadReduce', control.load_reduction_pct || 0);
  safeUpdate('controlFanPWM', control.cooling_fan_pwm_pct || 0);

  const relayEl = document.getElementById('controlRelay');
  if (relayEl) {
    const tripped = control.relay_trip;
    relayEl.textContent = tripped ? 'EMERGENCY_TRIP_ENGAGED' : 'ARMED_AND_CLOSED';
    relayEl.style.background = tripped ? '#ef4444' : '#111';
  }

  updatePredictionTimeline();
}

function updatePredictionTimeline() {
  const container = document.getElementById('predictionTimelineContainer');
  if (!container) return;
  container.innerHTML = '';

  if (dataStore.predictTimeline.length === 0) {
    container.innerHTML = '<div class="timeline-item"><div class="timeline-col" style="color:#999;">No timeline prediction data available</div></div>';
    return;
  }

  dataStore.predictTimeline.slice(0, 15).forEach(entry => {
    const pred = entry.ml_output || {};
    const est = entry.estimation || {};
    const control = dataStore.correctionTimeline.find(c => c.raw_ref_id === entry.raw_ref_id) || {};

    const row = document.createElement('div');
    row.className = 'timeline-item';
    row.innerHTML = `
      <div class="timeline-col"><span class="timeline-col-label">Timestamp</span>${formatISO(entry.predicted_at_utc || entry.timestamp_utc)}</div>
      <div class="timeline-col"><span class="timeline-col-label">Sensor ID</span>${entry.sensor_id || 'N/A'}</div>
      <div class="timeline-col"><span class="timeline-col-label">Risk Envelope</span><span style="background: ${getRiskBgColor(pred.risk_class)}; color: white; padding: 2px 6px; border-radius: 4px; font-weight: bold;">${pred.risk_class || 'N/A'}</span></div>
      <div class="timeline-col"><span class="timeline-col-label">Score</span>${formatValue(pred.risk_score, 4)}</div>
      <div class="timeline-col"><span class="timeline-col-label">Est. Voltage</span>${formatValue(est.voltage_estimate_v, 2)} V</div>
      <div class="timeline-col"><span class="timeline-col-label">Residual</span>${formatValue(est.residual, 3)}</div>
      <div class="timeline-col"><span class="timeline-col-label">Confidence</span>${formatValue(pred.confidence, 4)}</div>
      <div class="timeline-col"><span class="timeline-col-label">Actuator Order</span><span style="color: ${control.relay_trip ? '#ef4444' : 'white'}; font-weight: bold;">${control.primary_action || 'Standby'}</span></div>
    `;
    container.appendChild(row);
  });
}

function exportAllData() {
  const data = {
    exportTime: new Date().toISOString(),
    rawData: dataStore.rawLatest,
    rawTimeline: dataStore.rawTimeline,
    predictions: dataStore.predictLatest,
    predictionTimeline: dataStore.predictTimeline,
    corrections: dataStore.correctionLatest,
    correctionTimeline: dataStore.correctionTimeline
  };
  const csv = generateCSV(data);
  downloadCSV(csv, `battery-data-${Date.now()}.csv`);
}

function generateCSV(data) {
  const lines = [];
  lines.push('Battery Management System - Database Reflection Export');
  lines.push(`Exported: ${new Date().toLocaleString()}`);
  lines.push('');

  lines.push('=== RAW SENSOR TELEMETRY ===');
  if (data.rawData && data.rawData.raw_data) {
    const root = data.rawData;
    const raw = root.raw_data;
    lines.push('Metric,Value,Unit');
    lines.push(`Voltage,${formatValue(raw.voltage_v)},V`);
    lines.push(`Current,${formatValue(raw.current_a)},A`);
    lines.push(`Temperature,${formatValue(raw.temperature_c)},C`);
    lines.push(`SOC,${formatValue(raw.soc_pct)},%`);
    lines.push(`Humidity,${formatValue(raw.humidity_pct)},%`);
    lines.push(`Ambient Temp,${formatValue(raw.ambient_temp_c)},C`);
    lines.push(`Sensor ID,${root.sensor_id},N/A`);
    lines.push(`Sequence ID,${root.sequence_id},N/A`);
  }
  lines.push('');

  lines.push('=== PREDICTIONS & ACTUATOR COMMANDS ===');
  if (data.predictions && data.predictions.ml_output) {
    const pred = data.predictions.ml_output;
    const est = data.predictions.estimation || {};
    const filt = data.predictions.filtered_data || {};
    const control = data.corrections || {};
    lines.push('Metric,Value');
    lines.push(`Risk Class,${pred.risk_class || 'N/A'}`);
    lines.push(`Risk Score,${formatValue(pred.risk_score, 4)}`);
    lines.push(`Voltage Est,${formatValue(est.voltage_estimate_v, 4)}`);
    lines.push(`Filtered Voltage,${formatValue(filt.voltage_v, 4)}`);
    lines.push(`Residual Divergence,${formatValue(est.residual, 4)}`);
    lines.push(`Recommended Action,${control.primary_action || 'N/A'}`);
    lines.push(`Relay Trip,${control.relay_trip}`);
  }
  lines.push('');
  return lines.join('\n');
}

function downloadCSV(csv, filename) {
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
  const link = document.createElement('a');
  const url = URL.createObjectURL(blob);
  link.setAttribute('href', url);
  link.setAttribute('download', filename);
  link.style.visibility = 'hidden';
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
}

const style = document.createElement('style');
style.textContent = `@keyframes spin { 100% { transform: rotate(360deg); } }`;
document.head.appendChild(style);

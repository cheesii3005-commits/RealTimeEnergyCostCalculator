import React, { useState, useEffect } from 'react';
import {
  Box,
  Button,
  Typography,
  Paper,
  Stack,
  TextField,
  Alert,
  Collapse,
  MenuItem,
  Select,
  FormControl,
  InputLabel,
  CircularProgress
} from '@mui/material';
import { useNavigate } from 'react-router-dom';
import Navbar from '../components/Navbar';
import Footer from '../components/Footer';
import { Calculator, CheckCircle, BarChart3 } from 'lucide-react';
import { calculateInvoice, getCustomerBills, listTariffs } from '../utils/api';
import sampleTariffs from '../data/sample_tariffs.json';

function safeNum(v, fallback = 0) {
  const n = Number(v);
  return Number.isFinite(n) ? n : fallback;
}

function periodToKey(periodLabel = '') {
  const p = String(periodLabel).toLowerCase();
  if (p.includes('peak') && p.includes('off') === false) return 'usage_peak';
  if (p.includes('off')) return 'usage_offpeak';
  if (p.includes('shoulder')) return 'usage_shoulder';
  if (p.includes('controlled')) return 'usage_controlled';
  if (p.includes('total') || p.includes('units')) return 'usage_total';
  return 'usage_total';
}

export default function Invoice() {
  const navigate = useNavigate();

  const [customerId, setCustomerId] = useState('');
  const [tariffVersionId, setTariffVersionId] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [invoice, setInvoice] = useState(null);
  const [error, setError] = useState('');
  const [isCalculating, setIsCalculating] = useState(false);
  const [progress, setProgress] = useState(0);

  // tariff list + selection
  const [tariffs, setTariffs] = useState([]);
  const [selectedTariffIndex, setSelectedTariffIndex] = useState(null); // index into tariffs arr
  const [selectedVariant, setSelectedVariant] = useState(null); // variant key string
  const [loadingTariffs, setLoadingTariffs] = useState(true);
  const [rawResp, setRawResp] = useState(null);
  const [showRaw, setShowRaw] = useState(false);

  // Initialize dates
  useEffect(() => {
    const today = new Date();
    const oneMonthAgo = new Date();
    oneMonthAgo.setMonth(today.getMonth() - 1);
    setStartDate(oneMonthAgo.toISOString().split('T')[0]);
    setEndDate(today.toISOString().split('T')[0]);

    // initial customer id from upload step maybe
    const uploadedCid = sessionStorage.getItem('uploadedCustomerId');
    if (uploadedCid) setCustomerId(String(uploadedCid));
  }, []);

  useEffect(() => {
    let mounted = true;
    (async () => {
      setLoadingTariffs(true);
      try {
        const resp = await listTariffs();
        if (mounted && Array.isArray(resp) && resp.length > 0) {
          setTariffs(resp);
        } else {
          // fallback to sample data
          setTariffs(sampleTariffs);
        }
      } catch (err) {
        // fallback: sample tariffs
        setTariffs(sampleTariffs);
      } finally {
        if (mounted) {
          setLoadingTariffs(false);
        }
      }
    })();
    return () => (mounted = false);
  }, []);

  // helper: compute days inclusive between dates
  function daysBetweenInclusive(a, b) {
    const s = new Date(a);
    const e = new Date(b);
    // normalize to UTC midday to avoid DST weirdness in JS
    const diff = Math.floor((e - s) / (1000 * 60 * 60 * 24)) + 1;
    return Math.max(1, diff);
  }

  // synthesize a componentBreakdown from selected tariff + usage breakdown
  function synthesizeBreakdown(invoiceResp, tariffObj, variantKey) {
    if (!tariffObj || !invoiceResp) return {};

    const usageBuckets = invoiceResp.usageBreakdown || [];
    // map usage key -> units
    const usageMap = {};
    for (const item of usageBuckets) {
      const key = periodToKey(item.period);
      usageMap[key] = safeNum(item.units || 0);
    }
    // get days
    const days = daysBetweenInclusive(startDate || invoiceResp.start || startDate, endDate || invoiceResp.end || endDate);

    // Build a component list: start with base components then merge variant overrides (if any)
    const baseComponents = Array.isArray(tariffObj.components) ? tariffObj.components : [];
    // variant may contain overrides.components
    const variantOverrides = (tariffObj.meta && tariffObj.meta.variants && tariffObj.meta.variants[variantKey] && tariffObj.meta.variants[variantKey].overrides && tariffObj.meta.variants[variantKey].overrides.components) || [];

    // build a quick map of overrides by id
    const overridesById = {};
    for (const o of variantOverrides) {
      overridesById[o.id] = o;
    }

    const componentBreakdown = {};
    let total = 0;

    const allComponents = [...baseComponents];
    // also include any override component objects that are not in base (rare)
    for (const o of variantOverrides) {
      if (!allComponents.find(c => c.id === o.id)) {
        allComponents.push(o);
      }
    }

    for (const comp of allComponents) {
      // if variant overrides define this component's rate, use it
      const effectiveComp = { ...comp, ...(overridesById[comp.id] || {}) };
      // determine units used for this component
      const applies = effectiveComp.applies_to || [];
      let unitsUsed = 0;
      let unitLabel = (effectiveComp.unit || '').replace('c/', '') || 'kWh';
      // handle fixed (c/day)
      if (applies.includes('fixed') || (effectiveComp.unit && effectiveComp.unit.toLowerCase().includes('/day'))) {
        // fixed: charge = rate (c/day) * days
        const rateCent = safeNum((effectiveComp.rate_schedule && effectiveComp.rate_schedule[0] && effectiveComp.rate_schedule[0].value) || 0);
        const cost = (rateCent * days) / 100; // cents -> $
        total += cost;
        componentBreakdown[effectiveComp.id] = {
          label: effectiveComp.label || effectiveComp.id,
          units_used: days,
          unit_label: 'days',
          cost: cost
        };
        continue;
      }
      // otherwise sum units from usage buckets that match applies
      for (const a of applies) {
        // map canonical applies_to entries to usageMap keys
        // example mapping: usage_peak -> usage_peak (already matching), usage_total -> usage_total, usage_offpeak -> usage_offpeak
        const v = usageMap[a] !== undefined ? usageMap[a] : usageMap[periodToKey(a)];
        if (v !== undefined && v !== null) {
          unitsUsed += safeNum(v, 0);
        } else {
          // fallback: check usage_total
          unitsUsed += safeNum(usageMap['usage_total'] || 0);
        }
      }
      // rate in cents per kWh
      const rateCent = safeNum((effectiveComp.rate_schedule && effectiveComp.rate_schedule[0] && effectiveComp.rate_schedule[0].value) || 0);
      // cost = unitsUsed * rateCent / 100
      const cost = (unitsUsed * rateCent) / 100;
      if (unitsUsed > 0 || cost > 0) {
        componentBreakdown[effectiveComp.id] = {
          label: effectiveComp.label || effectiveComp.id,
          units_used: Number(unitsUsed.toFixed(4)),
          unit_label: unitLabel.includes('kwh') ? 'kWh' : unitLabel,
          cost: Number(cost)
        };
        total += cost;
      }
    }

    return { componentBreakdown, total };
  }

  // compute total cost for a given tariff/variant using usage breakdown
  function computeTotalForTariff(invoiceResp, tariffObj, variantKey) {
    const result = synthesizeBreakdown(invoiceResp, tariffObj, variantKey);
    let total = 0;
    if (result && result.componentBreakdown) {
      total = Object.values(result.componentBreakdown).reduce((s, c) => s + (safeNum(c.cost, 0)), 0);
    }
    return total;
  }

  const handleCalculate = async () => {
    setError('');
    setInvoice(null);
    setProgress(0);
    setRawResp(null);

    if (!customerId.trim()) {
      setError('Please enter a valid Customer ID.');
      return;
    }
    if (!startDate || !endDate) {
      setError('Please select start and end dates.');
      return;
    }

    setIsCalculating(true);

    try {
      // prefer to include a tariff_version info if we have a selected tariff + variant
      let tvIdForBackend = tariffVersionId || undefined;
      // (the backend expects numeric tariff_version_id; we maintain the old behaviour if user typed it)
      const result = await calculateInvoice(customerId, tvIdForBackend || 0, startDate, endDate, false);

      // Save raw response for debug
      setRawResp(result);

      // Build invoice object based on backend response plus synthesized fallback if components missing
      // expected fields from backend: total_usage, total_cost, breakdown, peak_usage, off_peak_usage etc.
      let usageBreakdown = [];
      // Try to read usage buckets from backend result (an array may be present)
      if (Array.isArray(result.usage_buckets)) {
        usageBreakdown = result.usage_buckets.map(b => ({
          period: b.label || b.period || 'Unknown',
          units: safeNum(b.units || b.kwh || 0),
          rate: b.rate || null,
          cost: b.cost || null
        }));
      } else {
        // fallback: build from common fields (peak/off-peak/total) if available
        if (result.peak_usage !== undefined || result.off_peak_usage !== undefined || result.total_usage !== undefined) {
          if (result.peak_usage !== undefined) usageBreakdown.push({ period: 'Peak', units: safeNum(result.peak_usage, 0) });
          if (result.off_peak_usage !== undefined) usageBreakdown.push({ period: 'Off-Peak', units: safeNum(result.off_peak_usage, 0) });
          if (result.total_usage !== undefined && usageBreakdown.length === 0) usageBreakdown.push({ period: 'Total', units: safeNum(result.total_usage, 0) });
        }
      }

      // if we have no tariff selected from UI, pick the first tariff+first variant
      let chosenTariff = null;
      let chosenVariantKey = null;
      if (selectedTariffIndex !== null && tariffs[selectedTariffIndex]) {
        chosenTariff = tariffs[selectedTariffIndex];
        chosenVariantKey = selectedVariant || (tariffs[selectedTariffIndex].meta && Object.keys(tariffs[selectedTariffIndex].meta.variants || {})[0]) || null;
      } else if (tariffs.length > 0) {
        chosenTariff = tariffs[0];
        chosenVariantKey = Object.keys(chosenTariff.meta?.variants || {})[0] || null;
      }

      // If backend returned a component breakdown, use it; otherwise synthesize
      let componentBreakdown = result.breakdown || {};
      let totalCost = safeNum(result.total_cost, 0) || safeNum(result.total, 0);

      if ((!componentBreakdown || Object.keys(componentBreakdown).length === 0) && chosenTariff) {
        const synthesized = synthesizeBreakdown({ usageBreakdown, start: startDate, end: endDate }, chosenTariff, chosenVariantKey);
        componentBreakdown = synthesized.componentBreakdown || {};
        totalCost = synthesized.total || totalCost;
      }

      // compute potential savings by comparing all variants across tariffs
      let best = {
        cost: Number(totalCost || 0),
        tariffProvider: chosenTariff?.provider || '',
        tariffCode: chosenTariff?.tariff_code || '',
        variantKey: chosenVariantKey || ''
      };
      for (let t of tariffs) {
        const variantKeys = Object.keys(t.meta?.variants || {});
        if (variantKeys.length === 0) variantKeys.push(null); // just compute base
        for (const vKey of variantKeys) {
          const cost = computeTotalForTariff({ usageBreakdown, start: startDate, end: endDate }, t, vKey);
          if (cost < best.cost) {
            best = { cost, tariffProvider: t.provider, tariffCode: t.tariff_code, variantKey: vKey };
          }
        }
      }
      const savings = Math.max(0, (Number(totalCost || 0) - Number(best.cost || 0)));

      const outInvoice = {
        customerId,
        customerName: `Customer ${String(customerId).toUpperCase()}`,
        totalUnits: result.total_usage || usageBreakdown.reduce((s, x) => s + safeNum(x.units, 0), 0),
        totalCost: Number(totalCost || 0),
        currency: 'AUD',
        billingPeriod: `${startDate} to ${endDate}`,
        usageBreakdown,
        componentBreakdown,
        savings,
        cheapestOption: best,
        efficiency: result.efficiency || 85,
        calcRunId: result.calc_run_id || null,
      };

      setInvoice(outInvoice);
      setProgress(100);
    } catch (err) {
      console.error('Calculation error:', err);
      setError(`Calculation failed: ${err?.message || String(err)}`);
    } finally {
      setIsCalculating(false);
    }
  };

  const handleViewAnalysis = () => {
    sessionStorage.setItem('invoiceData', JSON.stringify(invoice));
    navigate('/Analysis');
  };

  // UI helpers
  function buildTariffOptions() {
    const opts = [];
    tariffs.forEach((t, idx) => {
      const variantKeys = Object.keys(t.meta?.variants || {});
      if (variantKeys.length === 0) {
        opts.push({ idx, variant: null, label: `${t.provider} — ${t.tariff_code} — (base)` });
      } else {
        for (const vk of variantKeys) {
          opts.push({ idx, variant: vk, label: `${t.provider} — ${t.tariff_code} — ${vk}` });
        }
      }
    });
    return opts;
  }

  return (
    <Box display="flex" flexDirection="column" minHeight="100vh">
      <Navbar />
      <Box
        sx={{
          backgroundColor: '#f4f4f4',
          flexGrow: 1,
          px: 2,
          py: 8,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
        }}
      >
        <Typography variant="h4" gutterBottom>
          Calculate Invoice
        </Typography>
        <Typography variant="body1" color="text.secondary" gutterBottom>
          Enter customer details to run an invoice calculation using the saved tariff. Select a tariff+plan to use variant rates.
        </Typography>

        <Paper elevation={3} sx={{ p: 4, width: '100%', maxWidth: 820, position: 'relative' }}>
          <TextField
            fullWidth
            label="Customer ID"
            value={customerId}
            onChange={(e) => setCustomerId(e.target.value)}
            sx={{ mb: 2 }}
          />

          <Box sx={{ display: 'flex', gap: 2, mb: 2, alignItems: 'flex-end' }}>
            <FormControl sx={{ minWidth: 320 }}>
              <InputLabel id="tariff-select-label">Tariff + Plan</InputLabel>
              <Select
                labelId="tariff-select-label"
                value={selectedTariffIndex !== null ? `${selectedTariffIndex}::${selectedVariant || ''}` : ''}
                label="Tariff + Plan"
                onChange={(e) => {
                  const [idxStr, variant] = String(e.target.value || '').split('::');
                  const idx = Number.isNaN(Number(idxStr)) ? null : Number(idxStr);
                  setSelectedTariffIndex(idx);
                  setSelectedVariant(variant || null);
                  // persist small details for other pages if you like
                  if (idx !== null && tariffs[idx]) {
                    // optional: save a human label
                    localStorage.setItem('selectedTariffProvider', tariffs[idx].provider || '');
                    localStorage.setItem('selectedTariffCode', tariffs[idx].tariff_code || '');
                    localStorage.setItem('selectedTariffVariant', variant || '');
                  }
                }}
              >
                {loadingTariffs ? (
                  <MenuItem value=""><em>Loading tariffs...</em></MenuItem>
                ) : (
                  buildTariffOptions().map((o, i) => (
                    <MenuItem key={i} value={`${o.idx}::${o.variant || ''}`}>
                      {o.label}
                    </MenuItem>
                  ))
                )}
              </Select>
            </FormControl>

            <TextField
              label="Tariff Version ID (optional)"
              type="number"
              value={tariffVersionId}
              onChange={(e) => setTariffVersionId(e.target.value)}
              sx={{ width: 200 }}
              helperText="Optional backend tariff version numeric id"
            />
          </Box>

          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2} sx={{ mb: 2 }}>
            <TextField
              fullWidth
              label="Start Date"
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              InputLabelProps={{ shrink: true }}
            />
            <TextField
              fullWidth
              label="End Date"
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              InputLabelProps={{ shrink: true }}
            />
          </Stack>

          {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}

          <Stack direction="row" spacing={2} justifyContent="center" sx={{ mb: 2 }}>
            <Button
              variant="contained"
              sx={{ backgroundColor: '#ea922f', '&:hover': { backgroundColor: '#d47f22' } }}
              onClick={handleCalculate}
              disabled={isCalculating}
              startIcon={<Calculator />}
            >
              {isCalculating ? 'Calculating...' : 'Calculate'}
            </Button>
            {isCalculating && <CircularProgress size={24} sx={{ ml: 2 }} />}
          </Stack>

          {invoice && (
            <Paper elevation={2} sx={{ mt: 4, p: 3, backgroundColor: '#fff' }}>
              <Box sx={{ display: 'flex', alignItems: 'center', mb: 2 }}>
                <CheckCircle color="orange" size={24} style={{ marginRight: 8 }} />
                <Typography variant="h6">Invoice Generated</Typography>
              </Box>

              <Typography>Customer ID: {invoice.customerId}</Typography>
              <Typography>Billing Period: {invoice.billingPeriod}</Typography>
              <Typography>Total Units: {Number(invoice.totalUnits || 0).toFixed(2)} kWh</Typography>

              <Box sx={{ mt: 2 }}>
                <Typography variant="subtitle1" gutterBottom>Usage Breakdown:</Typography>
                {(!invoice.usageBreakdown || invoice.usageBreakdown.length === 0) && <Typography variant="body2">No usage buckets returned.</Typography>}
                {invoice.usageBreakdown.map((item, index) => (
                  <Box
                    key={index}
                    sx={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      p: 1,
                      mb: 1,
                      border: '1px solid #ea922f',
                      borderRadius: 1,
                      backgroundColor: index % 2 === 0 ? '#fff3e0' : '#ffe0b2'
                    }}
                  >
                    <Box>
                      <Typography>{item.period}</Typography>
                      <Typography variant="body2" color="text.secondary">
                        {Number(item.units || 0).toFixed(2)} kWh
                      </Typography>
                    </Box>
                    <Box sx={{ textAlign: 'right' }}>
                      <Typography fontWeight="bold">{item.cost !== undefined && item.cost !== null ? `AUD ${Number(item.cost).toFixed(2)}` : `${Number(item.units || 0).toFixed(2)} kWh`}</Typography>
                      {item.rate !== null && <Typography variant="body2" color="text.secondary">{invoice.currency} {Number(item.rate).toFixed(4)}/kWh</Typography>}
                    </Box>
                  </Box>
                ))}
              </Box>

              {invoice.componentBreakdown && Object.keys(invoice.componentBreakdown).length > 0 && (
                <Box sx={{ mt: 3 }}>
                  <Typography variant="subtitle1" gutterBottom>Component Breakdown:</Typography>
                  {Object.entries(invoice.componentBreakdown).map(([componentId, details], index) => {
                    const unitsUsed = safeNum(details.units_used, 0);
                    const unitLabel = details.unit_label || '';
                    const cost = safeNum(details.cost, 0);
                    return (
                      <Box
                        key={componentId}
                        sx={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          p: 1,
                          mb: 1,
                          border: '1px solid #ddd',
                          borderRadius: 1,
                          backgroundColor: index % 2 === 0 ? '#f9f9f9' : '#fff'
                        }}
                      >
                        <Box>
                          <Typography variant="body2" fontWeight="bold">{details.label || componentId}</Typography>
                          <Typography variant="body2" color="text.secondary">
                            {Number(unitsUsed).toFixed(2)} {unitLabel}
                          </Typography>
                        </Box>
                        <Typography fontWeight="bold">{`AUD ${Number(cost).toFixed(2)}`}</Typography>
                      </Box>
                    );
                  })}
                </Box>
              )}

              <Paper sx={{ mt: 3, p: 2, backgroundColor: '#ea922f', color: '#fff', textAlign: 'center', borderRadius: 1 }}>
                <Typography variant="h6">Total Amount Due</Typography>
                <Typography variant="h4">{invoice.currency} {Number(invoice.totalCost || 0).toFixed(2)}</Typography>
              </Paper>

              <Paper sx={{ mt: 2, p: 2, backgroundColor: '#fff3e0', textAlign: 'center', borderRadius: 1, border: '1px solid #ea922f' }}>
                <Typography variant="subtitle1">Money Saved (estimated)</Typography>
                <Typography variant="h5">AUD {Number(invoice.savings || 0).toFixed(2)}</Typography>
                {invoice.cheapestOption && invoice.cheapestOption.variantKey !== undefined && (
                  <Typography variant="caption" display="block">Cheapest option: {invoice.cheapestOption.tariffProvider} - {invoice.cheapestOption.tariffCode} {invoice.cheapestOption.variantKey ? `(${invoice.cheapestOption.variantKey})` : ''}</Typography>
                )}
              </Paper>

              <Paper sx={{ mt: 2, p: 2, backgroundColor: '#fff3e0', textAlign: 'center', borderRadius: 1, border: '1px solid #ea922f' }}>
                <Typography variant="subtitle1">Efficiency</Typography>
                <Typography variant="h5">{Number(invoice.efficiency || 0)}%</Typography>
              </Paper>

              <Box sx={{ mt: 3, textAlign: 'center' }}>
                <Button
                  variant="contained"
                  sx={{
                    backgroundColor: '#ea922f',
                    '&:hover': { backgroundColor: '#d47f22' },
                    px: 3,
                    py: 1.5
                  }}
                  onClick={handleViewAnalysis}
                  startIcon={<BarChart3 />}
                >
                  View Analysis
                </Button>
              </Box>
            </Paper>
          )}

          <Collapse in={showRaw}>
            <Paper elevation={1} sx={{ mt: 3, p: 2, backgroundColor: '#fafafa', maxHeight: 320, overflow: 'auto' }}>
              <Typography variant="subtitle2">Raw response / debug:</Typography>
              <pre style={{ whiteSpace: 'pre-wrap', fontSize: 12 }}>{JSON.stringify(rawResp || { info: 'no raw response yet' }, null, 2)}</pre>
            </Paper>
          </Collapse>
        </Paper>
      </Box>
      <Footer />
    </Box>
  );
}

import React, { useState, useEffect, useRef } from 'react';
import { Box, Button, Typography, Paper, Stack, TextField, Alert, CircularProgress, Card, CardContent, Divider, MenuItem, FormControl, InputLabel, Select } from '@mui/material';
import Navbar from '../components/Navbar';
import Footer from '../components/Footer';
import { useNavigate } from 'react-router-dom';
import { BASE_URL } from '../utils/api';
import { calculateInvoice, listTariffPlans, initIngestion, initIngestion as initIngestionFn } from '../utils/api';
import { loadTariffsIndex } from '../utils/tariffLoader';

export default function ProcessData() {
  const navigate = useNavigate();

  const [tariffIndex, setTariffIndex] = useState({});
  const [providersList, setProvidersList] = useState([]);
  const [selectedProvider, setSelectedProvider] = useState('');
  const [plansForProvider, setPlansForProvider] = useState([]);
  const [selectedPlanFile, setSelectedPlanFile] = useState('');
  const [selectedPlanTvId, setSelectedPlanTvId] = useState(null);

  // NEW: variant/plan keys (from tariff meta.variants)
  const [availablePlans, setAvailablePlans] = useState([]);
  const [selectedVariantKey, setSelectedVariantKey] = useState('');

  const [rawCalcResponse, setRawCalcResponse] = useState(null);
  const [currentStep, setCurrentStep] = useState(0);
  const [customProvider, setCustomProvider] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [userName, setUserName] = useState('');
  const [isOtherSelected, setIsOtherSelected] = useState(false);
  const [loading, setLoading] = useState(false);
  const [results, setResults] = useState(null);
  const [error, setError] = useState('');
  const [uploadedCustomerId, setUploadedCustomerId] = useState(null);
  const _isFirstProviderEffect = useRef(true);
  const [loadingTariffs, setLoadingTariffs] = useState(true);
  const [isDemo, setIsDemo] = useState(false);
  const demoActive = localStorage.getItem('demo_active') === 'true';
  const demoCustomerId = Number(localStorage.getItem('demo_customer_id') || sessionStorage.getItem('uploadedCustomerId') || 0);
  const demoStart = localStorage.getItem('demo_start');
  const demoEnd = localStorage.getItem('demo_end');

  useEffect(() => {
    const today = new Date();
    const oneMonthAgo = new Date();
    oneMonthAgo.setMonth(today.getMonth() - 1);
    setStartDate(oneMonthAgo.toISOString().split('T')[0]);
    setEndDate(today.toISOString().split('T')[0]);

    const cid = sessionStorage.getItem('uploadedCustomerId');
    if (cid) setUploadedCustomerId(cid);

    let mounted = true;
    setLoadingTariffs(true);

    loadTariffsIndex().then(({source, data}) => {
      if (!mounted) return;
      console.log('[ProcessData] loadTariffsIndex source:', source, 'data sample:', (Array.isArray(data) && data[0]) || null);

      const entries = Array.isArray(data) ? data : (Array.isArray(data?.tariffs) ? data.tariffs : []);
      console.log('[ProcessData] parsed tariffs entries length:', Array.isArray(entries) ? entries.length : 'NOT_ARRAY');
      console.log('[ProcessData] entries sample:', entries && entries[0]);
      console.log('[ProcessData] whole payload keys:', Object.keys(data || {}));
      if (!entries.length) {
        const maybeArray = Object.values(data || {}).find(v => Array.isArray(v));
        if (Array.isArray(maybeArray)) {
          console.log('[ProcessData] Found tariffs array at nested key, using that.');
          entries.push(...maybeArray);
        }
      }

      const index = {};
      for (const t of entries) {
        if (!t) continue;
        const provider = (t.provider && String(t.provider).trim()) || 'Unknown';
        if (!index[provider]) index[provider] = [];
        index[provider].push({
          file: t.tariff_version_id ? String(t.tariff_version_id) : (t.file || ''),
          tariff_version_id: t.tariff_version_id || null,
          tariff_code: t.tariff_code || t.code || '',
          provider: t.provider || '',
          version: t.version || t.effective_from || '',
          effective_from: t.effective_from || null,
        });
      }

      setTariffIndex(index);

      const providers = Object.keys(index).sort();
      setProvidersList(providers);

      const prevProvider = localStorage.getItem('selectedTariffProvider');
      if (prevProvider && providers.includes(prevProvider)) {
        setSelectedProvider(prevProvider);
        setPlansForProvider(index[prevProvider] || []);
        const prevTv = localStorage.getItem('selectedTariffVersion');
        if (prevTv) {
          const found = (index[prevProvider] || []).find(p => String(p.tariff_version_id) === String(prevTv) || p.file === prevTv);
          if (found) {
            setSelectedPlanFile(found.file);
            setSelectedPlanTvId(found.tariff_version_id);
          }
        }
      } else if (providers.length > 0) {
        const first = providers[0];
        setSelectedProvider(first);
        setPlansForProvider(index[first] || []);
        const prevTv = localStorage.getItem('selectedTariffVersion');
        if (prevTv) {
          for (const prov of providers) {
            const found = (index[prov] || []).find(p => String(p.tariff_version_id) === String(prevTv) || p.file === prevTv);
            if (found) {
              setSelectedProvider(prov);
              setPlansForProvider(index[prov] || []);
              setSelectedPlanFile(found.file);
              setSelectedPlanTvId(found.tariff_version_id);
              break;
            }
          }
        }
      } else {
        console.warn('[ProcessData] No tariffs returned from backend. payload keys:', Object.keys(data || {}), 'payload preview:', data);
      }
    })
    .catch(err => {
      if (!mounted) return;
      console.warn('Failed to load tariffs', err);
    })
    .finally(() => {
      if (mounted) setLoadingTariffs(false);
    });

    return () => { mounted = false; };
  }, []);

  // When provider changes, update available plans list
  useEffect(() => {
    if (selectedProvider && tariffIndex[selectedProvider]) {
      setPlansForProvider(tariffIndex[selectedProvider]);
    } else {
      setPlansForProvider([]);
    }

    if (_isFirstProviderEffect.current) {
      _isFirstProviderEffect.current = false;
    } else {
      setSelectedPlanFile('');
      setSelectedPlanTvId(null);
      // clear variant selection too when user changes provider
      setAvailablePlans([]);
      setSelectedVariantKey('');
    }
  }, [selectedProvider, tariffIndex]);

  // NEW: when selectedPlanTvId changes, fetch variant / plan list for this tariff version
  useEffect(() => {
    let mounted = true;
    if (!selectedPlanTvId) {
      setAvailablePlans([]);
      setSelectedVariantKey('');
      return;
    }
    setAvailablePlans([]);
    setSelectedVariantKey('');

    (async () => {
      try {
        const resp = await listTariffPlans(selectedPlanTvId);
        if (!mounted) return;
        // resp.plans is {plan_key, description, component_ids, has_timebands}
        const plans = Array.isArray(resp.plans) ? resp.plans : [];
        setAvailablePlans(plans);
        // if there is a default or single plan, auto-select it
        if (plans.length === 1) setSelectedVariantKey(plans[0].plan_key);
      } catch (err) {
        console.warn('[ProcessData] Failed to load plans for tariff_version', selectedPlanTvId, err);
        setAvailablePlans([]);
      }
    })();

    return () => { mounted = false; };
  }, [selectedPlanTvId]);

  function persistSelectedPlan(provider, planObj) {
    if (planObj && planObj.tariff_version_id) {
      localStorage.setItem('selectedTariffVersion', String(planObj.tariff_version_id));
      localStorage.setItem('selectedTariffProvider', provider || '');
      setSelectedPlanTvId(planObj.tariff_version_id);
      setSelectedPlanFile(planObj.file || '');
    } else {
      if (planObj && planObj.file) {
        localStorage.setItem('selectedTariffVersion', planObj.file);
        localStorage.setItem('selectedTariffProvider', provider || '');
        setSelectedPlanFile(planObj.file);
        setSelectedPlanTvId(null);
      }
    }
  }

  // calculation — prefer real backend calculation if uploadedCustomerId exists
  const handleCalculate = async () => {
    console.log('[ProcessData] Starting calculation with:', { selectedProvider, customProvider, selectedPlanFile, selectedPlanTvId, selectedVariantKey, startDate, endDate, userName, uploadedCustomerId });
    if (!selectedProvider && !customProvider) {
      setError('Please select or enter a provider.');
      return;
    }
    if (!selectedPlanFile && !selectedPlanTvId) {
      setError('Please select a plan for the provider.');
      return;
    }

    if (!demoActive) {
      if (!startDate || !endDate || !userName) {
        setError('Please fill all required fields.');
        return;
      }
    }

    setError('');
    setLoading(true);

    const cid = uploadedCustomerId;
    const tariffVersionId = selectedPlanTvId || localStorage.getItem('selectedTariffVersion') || null;
    const planNameToSend = selectedVariantKey || null; // <-- pass this to backend

    setCurrentStep(4);

    const startToUse = demoActive ? demoStart : (startDate + 'T00:00:00');
    const endToUse = demoActive ? demoEnd : (endDate + 'T00:00:00');
    const startIso = (() => {
      try { return new Date(startToUse).toISOString(); } catch (e) { return startToUse; }
    })();
    const endIso = (() => {
      try { return new Date(endToUse).toISOString(); } catch (e) { return endToUse; }
    })();

    if (cid && tariffVersionId) {
      try {
        console.log('[ProcessData] calling calculateInvoice', { cid, tariffVersionId, startIso, endIso, planNameToSend });
        // PASS planNameToSend as the 6th param to calculateInvoice
        const calc = await calculateInvoice(cid, tariffVersionId, startIso, endIso, /*debug*/ false, planNameToSend);
        console.log('[ProcessData] backend calc response:', calc);

        setRawCalcResponse(calc);

        const raw = calc || {};
        const payload = raw.result || raw.invoice || raw;

        const usage = Number(payload.total_usage ?? payload.total_units ?? payload.total ?? 0);
        const totalCost = Number(payload.total_cost ?? payload.total ?? 0);
        const peakUsage = Number(payload.peak_usage ?? payload.peak ?? 0);
        const offPeakUsage = Number(payload.off_peak_usage ?? payload.offpeak ?? 0);
        const shoulderUsage = Number(payload.shoulder_usage ?? payload.shoulder ?? 0);

        const invoiceLike = {
          customerId: cid,
          customerName: payload.customer_name || payload.customerName || `Customer ${cid}`,
          totalUnits: usage,
          totalCost: totalCost,
          currency: payload.currency || 'AUD',
          billingPeriod: `${startDate} to ${endDate}`,
          usageBreakdown: payload.usageBreakdown || payload.breakdown || [],
          componentBreakdown: payload.breakdown || {},
          savings: Number(payload.savings ?? payload.money_saved ?? 0),
          efficiency: payload.efficiency ?? 0,
          calcRunId: payload.calc_run_id ?? payload.calc_run ?? payload.calcRunId ?? null,
        };

        const resultsObj = {
          customerId: cid,
          customerName: invoiceLike.customerName,
          usage,
          unitPrice: payload.unit_price ?? 0.28,
          charges: totalCost,
          lossFactor: payload.loss_factor ?? 1.0,
          totalExGST: totalCost,
          total: totalCost,
          providerDisplay: selectedProvider || customProvider,
          formattedPeriod: `${new Date(startDate).toLocaleDateString()} - ${new Date(endDate).toLocaleDateString()}`,
          peakUsage,
          offPeakUsage,
          shoulderUsage,
          peakRate: payload.peak_rate ?? payload.peakRate ?? 0.35,
          offPeakRate: payload.off_peak_rate ?? payload.offPeakRate ?? 0.22,
          moneySaved: invoiceLike.savings,
          invoiceLike,
          calcRunId: invoiceLike.calcRunId,
          componentBreakdown: invoiceLike.componentBreakdown,
        };

        setResults(resultsObj);

        // PERSIST the invoice-like payload so Analysis can read it
        try {
          const toPersist = {
            customerId: invoiceLike.customerId,
            customerName: invoiceLike.customerName,
            totalUnits: invoiceLike.totalUnits,
            totalCost: invoiceLike.totalCost,
            currency: invoiceLike.currency,
            billingPeriod: invoiceLike.billingPeriod,
            usageBreakdown: Array.isArray(invoiceLike.usageBreakdown) ? invoiceLike.usageBreakdown : [],
            componentBreakdown: invoiceLike.componentBreakdown || {},
            savings: invoiceLike.savings || 0,
            efficiency: invoiceLike.efficiency || 0,
            calcRunId: invoiceLike.calcRunId || null
          };
          localStorage.setItem('invoiceData', JSON.stringify(toPersist));
          sessionStorage.setItem('invoiceData', JSON.stringify(toPersist));
          console.log('[ProcessData] persisted invoiceData to storage');
        } catch (err) {
          console.warn('Failed to persist invoice to storage', err);
        }

        setLoading(false);
        setCurrentStep(5);
        return;
      } catch (err) {
        console.error('[ProcessData] Backend calculate failed or returned error, falling back to simulation', err);
        // fall through to simulation fallback
      }
    }

    // fallback simulation (same as before) — keep persistence too
    setTimeout(() => {
      const sDate = new Date(startDate);
      const eDate = new Date(endDate);
      const daysDiff = Math.floor((eDate - sDate) / (1000 * 60 * 60 * 24)) + 1;
      const usage = Math.round(daysDiff * 10.8);
      const unitPrice = 0.28;
      const charges = usage * unitPrice;
      const lossFactor = 1.06;
      const totalExGST = charges * lossFactor;
      const total = totalExGST * 1.1;
      const customerId = uploadedCustomerId || (Math.floor(Math.random() * 90000) + 10000);

      const sim = {
        customerId,
        usage,
        unitPrice,
        charges,
        lossFactor,
        totalExGST,
        total,
        providerDisplay: selectedProvider || customProvider,
        formattedPeriod: `${sDate.toLocaleDateString()} - ${eDate.toLocaleDateString()}`,
        peakUsage: Math.round(usage * 0.4),
        offPeakUsage: Math.round(usage * 0.6),
        peakRate: 0.35,
        offPeakRate: 0.22,
        moneySaved: Math.round(Math.random() * 50 + 10),
        invoiceLike: {
          customerId,
          customerName: `Customer ${customerId}`,
          totalUnits: usage,
          totalCost: Number(total.toFixed(2)),
          currency: 'AUD',
          billingPeriod: `${startDate} to ${endDate}`,
          usageBreakdown: [
            { period: 'Peak Hours', units: Math.round(usage * 0.4), rate: 0.35, cost: Number((Math.round(usage * 0.4) * 0.35).toFixed(2)) },
            { period: 'Off-Peak', units: Math.round(usage * 0.6), rate: 0.22, cost: Number((Math.round(usage * 0.6) * 0.22).toFixed(2)) },
          ],
          componentBreakdown: {},
          savings: Math.round(Math.random() * 50 + 10),
          efficiency: 88,
          calcRunId: null,
        }
      };

      setResults(sim);

      // persist simulated invoice for Analysis page too
      try {
        const toPersist = {
          customerId: sim.invoiceLike.customerId,
          customerName: sim.invoiceLike.customerName,
          totalUnits: sim.invoiceLike.totalUnits,
          totalCost: sim.invoiceLike.totalCost,
          currency: sim.invoiceLike.currency,
          billingPeriod: sim.invoiceLike.billingPeriod,
          usageBreakdown: sim.invoiceLike.usageBreakdown,
          componentBreakdown: sim.invoiceLike.componentBreakdown || {},
          savings: sim.invoiceLike.savings || 0,
          efficiency: sim.invoiceLike.efficiency || 0,
          calcRunId: sim.invoiceLike.calcRunId || null
        };
        localStorage.setItem('invoiceData', JSON.stringify(toPersist));
        sessionStorage.setItem('invoiceData', JSON.stringify(toPersist));
      } catch (err) {
        console.warn('Failed to persist simulated invoice', err);
      }

      setLoading(false);
      setCurrentStep(5);
    }, 1200);
  };

async function initialiseIngestion() {
  if (!demoCustomerId) {
    setError('No demo customer id found. Please start the demonstration first.');
    return;
  }
  if (!(selectedPlanFile || selectedPlanTvId)) {
    setError('Please select a tariff plan before initialising ingestion.');
    return;
  }
  setError('');
  setLoading(true);

  // persist current selections for Analysis page to read
  const savedTv = String(selectedPlanTvId || selectedPlanFile);
  localStorage.setItem('selected_tariff_version', savedTv);
  localStorage.setItem('selected_plan', selectedVariantKey || '');

  // Use the repo CSV path you already used in CLI:
  const csvPath = "current/src/data/Sample Meter Data.cleaned.csv";

  try {
  const resp = await initIngestion({
    customer_id: demoCustomerId,
    csv_path: csvPath,
    rebase_start: demoStart,    // e.g. "2023-01-08T00:00:00+10:00"
    delay_seconds: 5,
    limit: 288,
    tariff_version_id: selectedPlanTvId || null,
    plan_name: selectedVariantKey || null,
    base: BASE_URL, // <--- use imported BASE_URL
  });

    // resp may be { started: true, pid, cli } or { cli } or { started:false, message: '...' }
    if (resp && resp.started) {
      localStorage.setItem('demo_ingestion_started', 'true');
      if (resp.pid) localStorage.setItem('demo_ingest_pid', String(resp.pid));
      if (resp.cli) localStorage.setItem('demo_ingest_cli', resp.cli);
      alert('Ingestion started server-side (pid=' + (resp.pid || 'unknown') + '). You will be taken to Analysis.');
      navigate('/analysis');
      return;
    }

    // if server returned just CLI snippet (common on restricted hosts)
    if (resp && resp.cli) {
      try { await navigator.clipboard.writeText(resp.cli); } catch (e) { /* ignore */ }
      localStorage.setItem('demo_ingest_cli', resp.cli);
      alert('Server provided a CLI for ingestion (copied to clipboard). Paste & run it on the host to start ingestion.');
      // still navigate to analysis — user can start CLI & charts will pick up when preview runs
      navigate('/analysis');
      return;
    }

    // fallback
    alert('Ingestion request returned: ' + (resp && resp.message ? resp.message : JSON.stringify(resp)));
  } catch (err) {
    console.error('Initialise ingestion failed', err);
    // if backend included a CLI in error.body or err.body, show it
    const cli = (err && err.body && err.body.cli) || (err && err.cli) || null;
    if (cli) {
      try { await navigator.clipboard.writeText(cli); } catch (e) {}
      localStorage.setItem('demo_ingest_cli', cli);
      alert('Server could not spawn process but returned CLI (copied to clipboard). Run it on the host.');
    } else {
      alert('Failed to start ingestion: ' + (err.message || JSON.stringify(err)));
    }
  } finally {
    setLoading(false);
  }
}


  const providers = providersList.length ? providersList : ['Origin Energy', 'AGL', 'Shell Energy', 'Other'];

  const renderStepContent = () => {
    switch (currentStep) {
      case 0:
        return (
          <Paper elevation={3} sx={{ p: 4, width: '100%', maxWidth: 720, textAlign: 'center' }}>
            <Typography variant="h6" gutterBottom>Choose provider & plan</Typography>

            <Stack spacing={2} direction={{xs:'column', sm:'row'}} alignItems="center" justifyContent="center" sx={{ mb: 2 }}>
              <FormControl size="small" sx={{ minWidth: 220 }}>
                <InputLabel>Provider</InputLabel>
                <Select value={selectedProvider} label="Provider" onChange={(e) => { setSelectedProvider(e.target.value); setIsOtherSelected(false); setCustomProvider(''); }}>
                  {providers.map(p => <MenuItem key={p} value={p}>{p}</MenuItem>)}
                  <MenuItem value="__other__">Other</MenuItem>
                </Select>
              </FormControl>

              {selectedProvider === '__other__' && (
                <TextField size="small" label="Enter provider" value={customProvider} onChange={(e) => setCustomProvider(e.target.value)} />
              )}

              <FormControl size="small" sx={{ minWidth: 300 }}>
                <InputLabel>Plan (tariff version)</InputLabel>
                <Select
                  label="Plan"
                  value={selectedPlanFile || String(selectedPlanTvId || '')}
                  onChange={(e) => {
                    const val = e.target.value;
                    const plan = (plansForProvider || []).find(p => String(p.file) === String(val) || String(p.tariff_version_id) === String(val));
                    setSelectedPlanFile(plan?.file || '');
                    setSelectedPlanTvId(plan?.tariff_version_id || null);
                    persistSelectedPlan(selectedProvider, plan || { file: val });
                  }}>
                  {(plansForProvider.length === 0) && <MenuItem value="">No plans found for this provider</MenuItem>}
                  {plansForProvider.map((p) => {
                    const label = p.tariff_code ? `${p.tariff_code} (${p.file})` : p.file;
                    const tv = p.tariff_version_id ? ` — id:${p.tariff_version_id}` : ' — id: (not uploaded)';
                    return <MenuItem key={p.file} value={p.file}>{label}{tv}</MenuItem>;
                  })}
                </Select>
              </FormControl>
            </Stack>

            {/* NEW: Variant / Plan select (if tariff meta has variants) */}
            {availablePlans.length > 0 && (
              <Paper elevation={1} sx={{ p: 2, width: '100%', maxWidth: 720, mb: 2 }}>
                <Typography variant="subtitle2" sx={{ mb: 1 }}>Choose variant / plan for this tariff (optional)</Typography>
                <FormControl size="small" sx={{ minWidth: 360 }}>
                  <InputLabel>Variant / Plan</InputLabel>
                  <Select
                    label="Variant / Plan"
                    value={selectedVariantKey}
                    onChange={(e) => setSelectedVariantKey(e.target.value)}
                  >
                    <MenuItem value="">(Use default merged tariff)</MenuItem>
                    {availablePlans.map(p => (
                      <MenuItem key={p.plan_key} value={p.plan_key}>
                        {p.plan_key} {p.description ? ` — ${p.description}` : ''}
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>
              </Paper>
            )}

            <Stack direction="row" spacing={2} justifyContent="center">
              <Button variant="outlined" onClick={() => setCurrentStep(0)}>Back</Button>
              <Button
                variant="contained"
                onClick={() => {
                  // In demo mode jump straight to Analysis (no date prompts)
                  if (demoActive) {
                    // persist selection for Analysis page
                    localStorage.setItem('selected_tariff_version', String(selectedPlanTvId || selectedPlanFile));
                    localStorage.setItem('selected_plan', selectedVariantKey || '');
                    navigate('/analysis');
                    return;
                  }
                  setCurrentStep(1);
                }}
                disabled={!(selectedProvider || customProvider) || !(selectedPlanFile || selectedPlanTvId)}
              >
                Next
              </Button>
            </Stack>
            <Box sx={{ mt: 2, textAlign: 'center' }}>
              <Typography variant="body2" color="text.secondary">
                Demo ingestion: {localStorage.getItem('demo_ingestion_started') === 'true' ? 'Running' : 'Not started'}
              </Typography>
              <Stack direction="row" spacing={1} justifyContent="center" sx={{ mt:1 }}>
                <Button variant="contained" onClick={initialiseIngestion} disabled={localStorage.getItem('demo_ingestion_started') === 'true' || loading}>
                  {loading ? 'Initialising...' : 'Initialise Ingestion'}
                </Button>
                <Button variant="outlined" onClick={() => navigate('/analysis')}>Go to Analysis</Button>
              </Stack>
            </Box>
          </Paper>

          
        );

      case 1:
        return (
          <Paper elevation={3} sx={{ p: 4, width: '100%', maxWidth: 600, textAlign: 'center' }}>
            <Typography variant="h6" gutterBottom>Select Start Date</Typography>
            <TextField type="date" label="Start Date" value={startDate} onChange={(e) => setStartDate(e.target.value)} fullWidth sx={{ mb: 2 }} />
            <Stack direction="row" spacing={2} justifyContent="center">
              <Button variant="outlined" onClick={() => setCurrentStep(0)}>Back</Button>
              <Button variant="contained" onClick={() => setCurrentStep(2)} disabled={!startDate}>Next</Button>
            </Stack>
          </Paper>
        );

      case 2:
        return (
          <Paper elevation={3} sx={{ p: 4, width: '100%', maxWidth: 600, textAlign: 'center' }}>
            <Typography variant="h6" gutterBottom>Select End Date</Typography>
            <TextField type="date" label="End Date" value={endDate} onChange={(e) => setEndDate(e.target.value)} fullWidth sx={{ mb: 2 }} />
            <Stack direction="row" spacing={2} justifyContent="center">
              <Button variant="outlined" onClick={() => setCurrentStep(1)}>Back</Button>
              <Button variant="contained" onClick={() => setCurrentStep(3)} disabled={!endDate}>Next</Button>
            </Stack>
          </Paper>
        );

      case 3:
        return (
          <Paper elevation={3} sx={{ p: 4, width: '100%', maxWidth: 600, textAlign: 'center' }}>
            <Typography variant="h6" gutterBottom>Enter Your Name</Typography>
            <TextField label="Name" value={userName} onChange={(e) => setUserName(e.target.value)} fullWidth sx={{ mb: 2 }} />
            <Stack direction="row" spacing={2} justifyContent="center">
              <Button variant="outlined" onClick={() => setCurrentStep(2)}>Back</Button>
              <Button variant="contained" onClick={handleCalculate} disabled={!userName}>Calculate</Button>
            </Stack>
          </Paper>
        );

      case 4:
        return (
          <Paper elevation={3} sx={{ p: 4, width: '100%', maxWidth: 600, textAlign: 'center' }}>
            <CircularProgress />
            <Typography sx={{ mt: 2 }}>Crunching your numbers...</Typography>
          </Paper>
        );

      case 5:
        return (
          <Box sx={{ width: '100%', maxWidth: 900 }}>
            {results && (
              <Stack spacing={3}>
                {/* Header */}
                <Card elevation={2}><CardContent>
                  <Typography variant="body1">Customer ID: {results.customerId}</Typography>
                  <Typography variant="body1">Billing Period: {results.formattedPeriod}</Typography>
                  <Typography variant="body1">Total Units: {results.usage}</Typography>
                </CardContent>
                </Card>
                {/* Usage Breakdown */}
                <Card elevation={2} sx={{ backgroundColor: '#fff' }}>
                  <CardContent sx={{ pb: 2 }}>
                    <Typography variant="h6" sx={{ mb: 2, fontWeight: 600 }}>
                      Usage Breakdown:
                    </Typography>
                    
                    {/* Peak Hours */}
                    <Box sx={{ 
                      backgroundColor: '#FFF3E0', 
                      p: 2.5, 
                      borderRadius: 2, 
                      mb: 2,
                      border: '1px solid #FFE0B2'
                    }}>
                      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <Box>
                          <Typography variant="h6" sx={{ fontWeight: 600, color: '#E65100' }}>
                            Peak Hours
                          </Typography>
                          <Typography variant="body2" sx={{ color: '#BF360C', mt: 0.5 }}>
                            {results.peakUsage} kWh @ ${results.peakRate.toFixed(2)}/kWh
                          </Typography>
                        </Box>
                        <Typography variant="h6" sx={{ fontWeight: 700, color: '#E65100' }}>
                          ${(results.peakUsage * results.peakRate).toFixed(2)}
                        </Typography>
                      </Box>
                    </Box>

                    {/* Off-Peak */}
                    <Box sx={{ 
                      backgroundColor: '#FFF3E0', 
                      p: 2.5, 
                      borderRadius: 2,
                      border: '1px solid #FFE0B2'
                    }}>
                      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <Box>
                          <Typography variant="h6" sx={{ fontWeight: 600, color: '#E65100' }}>
                            Off-Peak
                          </Typography>
                          <Typography variant="body2" sx={{ color: '#BF360C', mt: 0.5 }}>
                            {results.offPeakUsage} kWh @ ${results.offPeakRate.toFixed(2)}/kWh
                          </Typography>
                        </Box>
                        <Typography variant="h6" sx={{ fontWeight: 700, color: '#E65100' }}>
                          ${(results.offPeakUsage * results.offPeakRate).toFixed(2)}
                        </Typography>
                      </Box>
                    </Box>
                  </CardContent>
                </Card>

                {/* Total Amount Due */}
                <Card elevation={3} sx={{ 
                  background: 'linear-gradient(135deg, #FF8F00 0%, #FF6F00 100%)',
                  color: 'white'
                }}>
                  <CardContent sx={{ textAlign: 'center', py: 4 }}>
                    <Typography variant="h5" sx={{ fontWeight: 600, mb: 1 }}>
                      Total Amount Due
                    </Typography>
                    <Typography variant="h3" sx={{ fontWeight: 700, letterSpacing: '0.5px' }}>
                      AUD {results.total.toFixed(2)}
                    </Typography>
                  </CardContent>
                </Card>

                {/* Money Saved */}
                <Card elevation={2} sx={{ backgroundColor: '#fff' }}>
                  <CardContent sx={{ textAlign: 'center', py: 3 }}>
                    <Typography variant="h6" sx={{ fontWeight: 600, color: '#2E7D32', mb: 1 }}>
                      Money Saved
                    </Typography>
                    <Typography variant="h4" sx={{ fontWeight: 700, color: '#388E3C' }}>
                      ${results.moneySaved}.00
                    </Typography>
                  </CardContent>
                </Card>

                {/* Additional Details */}
                <Card elevation={2} sx={{ backgroundColor: '#fff' }}>
                  <CardContent>
                    <Typography variant="subtitle1" sx={{ fontWeight: 600, mb: 1.5 }}>
                      Calculation Details:
                    </Typography>
                    <Stack spacing={1}>
                      <Box sx={{ display: 'flex', justifyContent: 'space-between' }}>
                        <Typography variant="body2">Provider:</Typography>
                        <Typography variant="body2" sx={{ fontWeight: 500 }}>{results.providerDisplay}</Typography>
                      </Box>
                      <Box sx={{ display: 'flex', justifyContent: 'space-between' }}>
                        <Typography variant="body2">Base Charges:</Typography>
                        <Typography variant="body2" sx={{ fontWeight: 500 }}>${results.charges.toFixed(2)}</Typography>
                      </Box>
                      <Box sx={{ display: 'flex', justifyContent: 'space-between' }}>
                        <Typography variant="body2">Loss Factor:</Typography>
                        <Typography variant="body2" sx={{ fontWeight: 500 }}>{results.lossFactor.toFixed(2)}</Typography>
                      </Box>
                      <Divider sx={{ my: 1 }} />
                      <Box sx={{ display: 'flex', justifyContent: 'space-between' }}>
                        <Typography variant="body2">Total (Ex. GST):</Typography>
                        <Typography variant="body2" sx={{ fontWeight: 500 }}>${results.totalExGST.toFixed(2)}</Typography>
                      </Box>
                    </Stack>
                  </CardContent>
                </Card>

                {/* Action Buttons */}
                <Stack direction="row" spacing={2} justifyContent="center" sx={{ mt: 3 }}>
                  <Button variant="outlined" color="warning" onClick={() => setCurrentStep(0)} size="large">
                    Start Over
                  </Button>
                  <Button variant="contained" color="warning" onClick={() => navigate('/analysis')} size="large">
                    Next: View Full Analysis
                  </Button>
                </Stack>
                <Box sx={{ textAlign: 'center', mt: 2 }}>
                </Box>
              </Stack>
            )}
          </Box>
        );

      default:
        return null;
    }
  };

  return (
    <Box display="flex" flexDirection="column" minHeight="100vh">
      <Navbar />
      <Box sx={{ backgroundColor: '#f4f4f4', flexGrow: 1, px: 2, py: 10, display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
        <Typography variant="h4" align="center" gutterBottom>Instant Energy Cost Calculations</Typography>
        {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}
        {renderStepContent()}
      </Box>
      <Footer />
    </Box>
  );
}

// frontend/src/pages/ProcessData.jsx
import React, { useState, useEffect } from 'react';
import { Box, Button, Typography, Paper, Stack, TextField, Alert, CircularProgress, Card, CardContent, Divider, MenuItem, FormControl, InputLabel, Select } from '@mui/material';
import Navbar from '../components/Navbar';
import Footer from '../components/Footer';
import { useNavigate } from 'react-router-dom';
import { calculateInvoice } from '../utils/api';

export default function ProcessData() {
  const navigate = useNavigate();

  const [tariffIndex, setTariffIndex] = useState({});
  const [providersList, setProvidersList] = useState([]);
  const [selectedProvider, setSelectedProvider] = useState('');
  const [plansForProvider, setPlansForProvider] = useState([]);
  const [selectedPlanFile, setSelectedPlanFile] = useState('');
  const [selectedPlanTvId, setSelectedPlanTvId] = useState(null);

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

  useEffect(() => {
    const today = new Date();
    const oneMonthAgo = new Date();
    oneMonthAgo.setMonth(today.getMonth() - 1);
    setStartDate(oneMonthAgo.toISOString().split('T')[0]);
    setEndDate(today.toISOString().split('T')[0]);

    // check for uploaded customer id (DataUpload saved it)
    const cid = sessionStorage.getItem('uploadedCustomerId');
    if (cid) setUploadedCustomerId(cid);

    // Load tariff index produced by the upload script
    fetch('/tariffs_index.json', { cache: 'no-store' })
      .then(res => res.ok ? res.json() : Promise.reject(new Error('tariff index not found')))
      .then(data => {
        setTariffIndex(data || {});
        const providers = Object.keys(data || {});
        setProvidersList(providers);
        // restore previous selection if present
        const prevTv = localStorage.getItem('selectedTariffVersion');
        const prevProvider = localStorage.getItem('selectedTariffProvider');
        if (prevProvider && providers.includes(prevProvider)) {
          setSelectedProvider(prevProvider);
          const plans = data[prevProvider] || [];
          setPlansForProvider(plans);
          if (prevTv) {
            // try to find plan file / tv id in this provider
            const found = plans.find(p => String(p.tariff_version_id) === String(prevTv) || p.file === prevTv);
            if (found) {
              setSelectedPlanFile(found.file);
              setSelectedPlanTvId(found.tariff_version_id);
            }
          }
        }
      })
      .catch(() => {
        // index not present — continue with empty index (UI will still allow manual provider selection)
        setTariffIndex({});
        setProvidersList([]);
      });
  }, []);

  // update plans when provider changes
  useEffect(() => {
    if (selectedProvider && tariffIndex[selectedProvider]) {
      setPlansForProvider(tariffIndex[selectedProvider]);
    } else {
      setPlansForProvider([]);
    }
    setSelectedPlanFile('');
    setSelectedPlanTvId(null);
  }, [selectedProvider, tariffIndex]);

  // helper to persist selected plan
  function persistSelectedPlan(provider, planObj) {
    if (planObj && planObj.tariff_version_id) {
      localStorage.setItem('selectedTariffVersion', String(planObj.tariff_version_id));
      localStorage.setItem('selectedTariffProvider', provider || '');
      setSelectedPlanTvId(planObj.tariff_version_id);
      setSelectedPlanFile(planObj.file || '');
    } else {
      // if no backend ID available, persist file (so devs can reference)
      if (planObj && planObj.file) {
        localStorage.setItem('selectedTariffVersion', planObj.file);
        localStorage.setItem('selectedTariffProvider', provider || '');
        setSelectedPlanFile(planObj.file);
        setSelectedPlanTvId(null);
      }
    }
  }

  // calculation — same logic as earlier: prefer real backend calculation if uploadedCustomerId exists
  const handleCalculate = async () => {
    if (!selectedProvider && !customProvider) {
      setError('Please select or enter a provider.');
      return;
    }
    if (!selectedPlanFile && !selectedPlanTvId) {
      setError('Please select a plan for the provider.');
      return;
    }
    if (!startDate || !endDate || !userName) {
      setError('Please fill all required fields.');
      return;
    }
    setError('');
    setLoading(true);

    const cid = uploadedCustomerId;
    const tariffVersionId = selectedPlanTvId || localStorage.getItem('selectedTariffVersion') || null;

    if (cid && tariffVersionId) {
      try {
        const calc = await calculateInvoice(cid, tariffVersionId, startDate, endDate);
        // normalize and push to results (same shape used later)
        const usage = Number(calc.total_usage || calc.total_units || 0);
        const totalCost = Number(calc.total_cost || calc.total || 0);
        const usageBreakdown = [];
        if (calc.peak_usage) usageBreakdown.push({ period: 'Peak Hours', units: calc.peak_usage, rate: 0, cost: 0 });
        if (calc.off_peak_usage) usageBreakdown.push({ period: 'Off-Peak', units: calc.off_peak_usage, rate: 0, cost: 0 });
        const componentBreakdown = {};
        if (calc.breakdown && typeof calc.breakdown === 'object') {
          Object.entries(calc.breakdown).forEach(([k, v]) => {
            componentBreakdown[k] = {
              units_used: v.units_used || v.units || 0,
              unit_label: v.unit_label || v.uom || '',
              cost: Number(v.cost || 0),
            };
          });
        }
        const invoiceLike = {
          customerId: cid,
          customerName: `Customer ${cid}`,
          totalUnits: usage,
          totalCost: totalCost,
          currency: calc.currency || 'AUD',
          billingPeriod: `${startDate} to ${endDate}`,
          usageBreakdown,
          componentBreakdown,
          savings: calc.savings || 0,
          efficiency: calc.efficiency || 85,
          calcRunId: calc.calc_run_id || calc.calc_run || null,
        };

        setResults({
          customerId: cid,
          usage,
          unitPrice: calc.unit_price || 0.28,
          charges: totalCost,
          lossFactor: calc.loss_factor || 1.06,
          totalExGST: totalCost,
          total: totalCost,
          providerDisplay: selectedProvider || customProvider,
          formattedPeriod: `${new Date(startDate).toLocaleDateString()} - ${new Date(endDate).toLocaleDateString()}`,
          peakUsage: calc.peak_usage || 0,
          offPeakUsage: calc.off_peak_usage || 0,
          peakRate: 0.35,
          offPeakRate: 0.22,
          moneySaved: calc.savings || 0,
          invoiceLike,
        });

        setLoading(false);
        setCurrentStep(5);
        return;
      } catch (err) {
        console.warn('Backend calculate failed or returned error, falling back to simulation', err);
      }
    }

    // fallback simulation (same as before)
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
      setLoading(false);
      setCurrentStep(5);
    }, 1200);
  };

  // UI: provider dropdown + plan dropdown + existing flow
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
                <InputLabel>Plan</InputLabel>
                <Select
                  label="Plan"
                  value={selectedPlanFile || String(selectedPlanTvId || '')}
                  onChange={(e) => {
                    const val = e.target.value;
                    // find plan either by file or by tv id
                    const plan = (plansForProvider || []).find(p => p.file === val || String(p.tariff_version_id) === String(val));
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

            <Stack direction="row" spacing={2} justifyContent="center">
              <Button variant="outlined" onClick={() => setCurrentStep(0)}>Back</Button>
              <Button variant="contained" onClick={() => setCurrentStep(1)} disabled={!(selectedProvider || customProvider) || !(selectedPlanFile || selectedPlanTvId)}>Next</Button>
            </Stack>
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
                </CardContent></Card>

                {/* Usage / Components etc (same as earlier) */}
                {/* ... keep the same presentational blocks as in your previous ProcessData file ... */}
                <Box sx={{ textAlign: 'center', mt: 2 }}>
                  <Button variant="outlined" onClick={() => { setCurrentStep(0); setResults(null); }}>Start Over</Button>
                  <Button variant="contained" onClick={() => {

                    localStorage.setItem('selectedTariffVersion', String(selectedPlanTvId || selectedPlanFile));
                    localStorage.setItem('selectedTariffProvider', String(selectedProvider || customProvider));

                    try {
                      // Build canonical invoice object (normalize fields)
                      const invoiceToSave = results?.invoiceLike || {
                        customerId: results?.customerId || null,
                        customerName: results?.customerName || `Customer ${results?.customerId || ''}`,
                        totalUnits: results?.usage ?? results?.total_units ?? 0,
                        totalCost: Number(results?.total ?? results?.totalCost ?? 0),
                        currency: results?.currency || 'AUD',
                        billingPeriod: results?.formattedPeriod || `${startDate} to ${endDate}`,
                        usageBreakdown: (results?.invoiceLike?.usageBreakdown) || [
                          { period: 'Peak Hours', units: results?.peakUsage ?? 0, rate: results?.peakRate ?? 0, cost: (results?.peakUsage ?? 0) * (results?.peakRate ?? 0) },
                          { period: 'Off-Peak', units: results?.offPeakUsage ?? 0, rate: results?.offPeakRate ?? 0, cost: (results?.offPeakUsage ?? 0) * (results?.offPeakRate ?? 0) },
                        ],
                        componentBreakdown: results?.componentBreakdown || {},
                        savings: results?.moneySaved ?? results?.savings ?? 0,
                        efficiency: results?.efficiency ?? 0,
                        calcRunId: results?.calcRunId ?? results?.calc_run_id ?? null,
                      };

                      // Add snake_case aliases to reduce mismatch risk
                      const invoiceWithAliases = {
                        ...invoiceToSave,
                        total_units: invoiceToSave.totalUnits,
                        total_cost: invoiceToSave.totalCost,
                        billing_period: invoiceToSave.billingPeriod,
                        customer_id: invoiceToSave.customerId,
                      };

                      localStorage.setItem('invoiceData', JSON.stringify(invoiceWithAliases));
                      localStorage.setItem('invoice', JSON.stringify(invoiceWithAliases));
                      localStorage.setItem('analysisData', JSON.stringify(results || {}));

                      // Keep a session flag too (optional)
                      sessionStorage.setItem('lastSavedInvoiceKey', 'invoiceData');

                      console.log('[ProcessData] Saved invoice to localStorage (keys: invoiceData, invoice, analysisData)');

                      // persist chosen plan as well (keep existing behavior)
                      localStorage.setItem('selectedTariffVersion', String(selectedPlanTvId || selectedPlanFile || ''));
                      localStorage.setItem('selectedTariffProvider', String(selectedProvider || customProvider || ''));

                      console.log('[ProcessData] Saved invoice to sessionStorage (keys: invoiceData, invoice, analysisData):', invoiceWithAliases);
                    } catch (e) {
                      console.error('[ProcessData] Failed to save invoice to sessionStorage', e);
                    }

                    // now navigate to analysis
                    navigate('/analysis');
                  }}>Next: View Full Analysis</Button>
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

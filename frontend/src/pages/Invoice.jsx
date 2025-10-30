// frontend/src/pages/Invoice.jsx
import React, { useState, useEffect } from 'react';
import { Box, Button, Typography, Paper, Stack, TextField, Alert, Collapse } from '@mui/material';
import { useNavigate } from 'react-router-dom';
import Navbar from '../components/Navbar';
import Footer from '../components/Footer';
import { Calculator, CheckCircle, BarChart3 } from 'lucide-react';
import { calculateInvoice, getCustomerBills } from '../utils/api';

function safeNum(v, fallback = 0) {
  const n = Number(v);
  return Number.isFinite(n) ? n : fallback;
}

export default function Invoice() {
  const navigate = useNavigate();
  const [customerId, setCustomerId] = useState('');
  const [tariffVersionId, setTariffVersionId] = useState(() => {
    return localStorage.getItem('selectedTariffVersion') || localStorage.getItem('lastSavedTariffVersion') || '';
  });
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [invoice, setInvoice] = useState(null);
  const [error, setError] = useState('');
  const [isCalculating, setIsCalculating] = useState(false);
  const [progress, setProgress] = useState(0);

  // debug / raw response
  const [rawResp, setRawResp] = useState(null);
  const [showRaw, setShowRaw] = useState(false);

  useEffect(() => {
    const today = new Date();
    const oneMonthAgo = new Date();
    oneMonthAgo.setMonth(today.getMonth() - 1);
    setStartDate(oneMonthAgo.toISOString().split('T')[0]);
    setEndDate(today.toISOString().split('T')[0]);
  }, []);

  // Auto-load last calc: try several fallbacks for customer id and tariff id
  useEffect(() => {
    const tryAutoLoad = async () => {
      // possible places where a customer id might be stored
      const cidCandidates = [
        sessionStorage.getItem('uploadedCustomerId'),
        localStorage.getItem('lastCustomerId'),
        sessionStorage.getItem('lastCustomerId'),
      ].filter(Boolean);

      const tvCandidates = [
        localStorage.getItem('selectedTariffVersion'),
        localStorage.getItem('lastSavedTariffVersion'),
      ].filter(Boolean);

      console.log('Invoice: auto-load candidates', { cidCandidates, tvCandidates });

      if (cidCandidates.length === 0 || tvCandidates.length === 0) {
        // nothing to auto-load
        return;
      }

      // Use the first numeric pair we find
      let chosenCid = null;
      for (const c of cidCandidates) {
        if (!c) continue;
        const asNum = Number(c);
        if (Number.isFinite(asNum)) {
          chosenCid = asNum;
          break;
        }
      }
      let chosenTv = null;
      for (const t of tvCandidates) {
        if (!t) continue;
        const asNum = Number(t);
        if (Number.isFinite(asNum)) {
          chosenTv = asNum;
          break;
        }
      }

      if (!chosenCid || !chosenTv) {
        console.warn('Invoice.auto-load skipped: no numeric customer/tariff found', { chosenCid, chosenTv });
        return;
      }

      try {
        console.log('Invoice: trying to getCustomerBills', chosenCid, chosenTv);
        const resp = await getCustomerBills(chosenCid, null, null, chosenTv);
        console.log('getCustomerBills response:', resp);
        setRawResp(resp);
        if (!resp) return;
        setInvoice(mapServerToInvoice(resp, chosenCid));
      } catch (err) {
        console.warn('getCustomerBills failed', err);
        setRawResp({ error: String(err) });
      }
    };

    tryAutoLoad();
  }, []);

  function mapServerToInvoice(result, customerNum) {
    const breakdown = result.breakdown || {};
    const currency = result.units || 'AUD';
    const totalUsage = safeNum(result.total_usage, 0);
    const peak = safeNum(result.peak_usage, 0);
    const offPeak = safeNum(result.off_peak_usage, 0);
    const shoulder = safeNum(result.shoulder_usage, 0);
    const totalCost = safeNum(result.total_cost, 0);

    const usageBreakdown = [];
    if (peak > 0) usageBreakdown.push({ period: 'Peak Hours', units: peak, rate: null, cost: null });
    if (offPeak > 0) usageBreakdown.push({ period: 'Off-Peak', units: offPeak, rate: null, cost: null });
    if (shoulder > 0) usageBreakdown.push({ period: 'Shoulder', units: shoulder, rate: null, cost: null });

    return {
      customerId: customerNum,
      customerName: `Customer ${String(customerNum).toUpperCase()}`,
      totalUnits: totalUsage,
      totalCost: totalCost,
      currency,
      billingPeriod: `${startDate} to ${endDate}`,
      usageBreakdown,
      componentBreakdown: breakdown,
      savings: result.savings || 0,
      efficiency: result.efficiency || 0,
      calcRunId: result.calc_run_id || null
    };
  }

  const handleCalculate = async () => {
    setError('');
    setInvoice(null);
    setRawResp(null);
    setProgress(0);

    if (!customerId.toString().trim()) {
      setError('Please enter a valid Customer ID.');
      return;
    }
    if (!startDate || !endDate) {
      setError('Please select start and end dates.');
      return;
    }
    setIsCalculating(true);

    try {
      console.log('calling calculateInvoice with', { customerId, tariffVersionId, startDate, endDate });
      const result = await calculateInvoice(customerId, tariffVersionId, startDate, endDate);
      console.log('calculateInvoice result:', result);
      setRawResp(result);

      setProgress(100);

      // persist last customer id and tariff so Invoice page can auto-load later
      try {
        localStorage.setItem('lastCustomerId', String(customerId));
        if (tariffVersionId) localStorage.setItem('lastSavedTariffVersion', String(tariffVersionId));
      } catch (e) { /* ignore */ }

      // Map result into invoice shape
      setInvoice(mapServerToInvoice(result, Number(customerId)));

    } catch (err) {
      console.error('Calculation error:', err);
      setError(err?.message ? `Calculation failed: ${err.message}` : `Calculation failed`);
      setRawResp({ error: String(err) });
    } finally {
      setIsCalculating(false);
    }

    const mappedInvoice = mapServerToInvoice(result, Number(customerId));

    // persist immediately so Analysis can read it
    try {
      sessionStorage.setItem('invoiceData', JSON.stringify(mappedInvoice));
      localStorage.setItem('lastCustomerId', String(customerId));
      if (tariffVersionId) localStorage.setItem('lastSavedTariffVersion', String(tariffVersionId));
    } catch (e) {
      console.warn('storage set failed', e);
    }

    setRawResp(result);
    setProgress(100);
    setInvoice(mappedInvoice);
  };

  // Manual debug helper: fetch latest saved calc for given customer + tariff
  const handleLoadLatestSaved = async () => {
    setError('');
    setRawResp(null);
    if (!customerId || !tariffVersionId) {
      setError('Provide both Customer ID and Tariff Version ID to load saved calc.');
      return;
    }
    const cidNum = Number(customerId);
    const tvNum = Number(tariffVersionId);
    if (!Number.isFinite(cidNum) || !Number.isFinite(tvNum)) {
      setError('Customer ID and Tariff Version ID must be numeric for saved-calc lookup.');
      return;
    }
    try {
      const resp = await getCustomerBills(cidNum, null, null, tvNum);
      console.log('getCustomerBills response:', resp);
      setRawResp(resp);
      if (!resp) {
        setError('No saved calculation found for that customer+tariff.');
        return;
      }
      setInvoice(mapServerToInvoice(resp, cidNum));
    } catch (err) {
      console.error('getCustomerBills error', err);
      setError(`getCustomerBills failed: ${err?.message || String(err)}`);
      setRawResp({ error: String(err) });
    }
  };

  const handleViewAnalysis = () => {
    sessionStorage.setItem('invoiceData', JSON.stringify(invoice));
    navigate('/Analysis');
  };

  return (
    <Box display="flex" flexDirection="column" minHeight="100vh">
      <Navbar />

      <Box sx={{ backgroundColor: '#f4f4f4', flexGrow: 1, px: 2, py: 8, display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
        <Typography variant="h4" gutterBottom>Calculate Invoice</Typography>
        <Typography variant="body1" color="text.secondary" gutterBottom>Enter customer details to run an invoice calculation using the saved tariff.</Typography>

        <Paper elevation={3} sx={{ p: 4, width: '100%', maxWidth: 700 }}>
          <TextField fullWidth label="Customer ID" value={customerId} onChange={(e) => setCustomerId(e.target.value)} sx={{ mb: 2 }} />
          <TextField fullWidth label="Tariff Version ID" type="number" value={tariffVersionId} onChange={(e) => setTariffVersionId(e.target.value)} sx={{ mb: 2 }} />
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2} sx={{ mb: 2 }}>
            <TextField fullWidth label="Start Date" type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} InputLabelProps={{ shrink: true }} />
            <TextField fullWidth label="End Date" type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} InputLabelProps={{ shrink: true }} />
          </Stack>

          {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}

          {isCalculating && (
            <Box sx={{ mb: 2 }}>
              <Box sx={{ display: 'flex', justifyContent: 'space-between', mb: 1 }}>
                <Typography variant="body2" color="text.secondary">Processing calculation...</Typography>
                <Typography variant="body2" color="orange">{progress}%</Typography>
              </Box>
              <Box sx={{ width: '100%', bgcolor: '#ddd', borderRadius: 1, height: 10 }}>
                <Box sx={{ width: `${progress}%`, height: '100%', bgcolor: 'orange', borderRadius: 1, transition: 'width 0.3s ease' }} />
              </Box>
            </Box>
          )}

          <Stack direction="row" spacing={2} justifyContent="center" sx={{ mt: 1 }}>
            <Button variant="contained" sx={{ backgroundColor: '#ea922f', '&:hover': { backgroundColor: '#d47f22' } }} onClick={handleCalculate} disabled={isCalculating} startIcon={<Calculator />}>
              {isCalculating ? 'Calculating...' : 'Calculate'}
            </Button>

            <Button variant="outlined" onClick={handleLoadLatestSaved} disabled={isCalculating}>
              Load latest saved calc
            </Button>

            <Button variant="text" onClick={() => { setShowRaw(s => !s); }}>
              {showRaw ? 'Hide debug' : 'Show debug'}
            </Button>
          </Stack>

          {invoice && (
            <Paper elevation={2} sx={{ mt: 4, p: 3, backgroundColor: '#fff' }}>
              <Box sx={{ display: 'flex', alignItems: 'center', mb: 2 }}>
                <CheckCircle color="orange" size={24} style={{ marginRight: 8 }} />
                <Typography variant="h6">Invoice Generated</Typography>
              </Box>

              <Typography>Customer ID: {invoice.customerId}</Typography>
              <Typography>Billing Period: {invoice.billingPeriod}</Typography>
              <Typography>Total Units: {Number(invoice.totalUnits).toFixed(2)} kWh</Typography>

              <Box sx={{ mt: 2 }}>
                <Typography variant="subtitle1" gutterBottom>Usage Breakdown:</Typography>
                {invoice.usageBreakdown.length === 0 && <Typography variant="body2">No usage buckets returned.</Typography>}
                {invoice.usageBreakdown.map((item, index) => (
                  <Box key={index} sx={{ display: 'flex', justifyContent: 'space-between', p: 1, mb: 1, border: '1px solid #ea922f', borderRadius: 1, backgroundColor: index % 2 === 0 ? '#fff3e0' : '#ffe0b2' }}>
                    <Box>
                      <Typography>{item.period}</Typography>
                      <Typography variant="body2" color="text.secondary">{Number(item.units || 0).toFixed(2)} kWh</Typography>
                    </Box>
                    <Box sx={{ textAlign: 'right' }}>
                      <Typography fontWeight="bold">{item.cost !== null ? `${invoice.currency} ${Number(item.cost).toFixed(2)}` : `${Number(item.units || 0).toFixed(2)} kWh`}</Typography>
                      {item.rate !== null && <Typography variant="body2" color="text.secondary">~{invoice.currency} {Number(item.rate).toFixed(4)}/kWh</Typography>}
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
                      <Box key={componentId} sx={{ display: 'flex', justifyContent: 'space-between', p: 1, mb: 1, border: '1px solid #ddd', borderRadius: 1, backgroundColor: index % 2 === 0 ? '#f9f9f9' : '#fff' }}>
                        <Box>
                          <Typography variant="body2" fontWeight="bold">{componentId}</Typography>
                          <Typography variant="body2" color="text.secondary">{unitsUsed} {unitLabel}</Typography>
                        </Box>
                        <Typography fontWeight="bold">{invoice.currency} {cost.toFixed(2)}</Typography>
                      </Box>
                    );
                  })}
                </Box>
              )}

              {invoice && invoice.componentBreakdown && Object.keys(invoice.componentBreakdown).length > 0 && (
                <Box sx={{ mt: 2, p: 1, border: '1px dashed #ddd', borderRadius: 1, backgroundColor: '#fafafa' }}>
                  <Typography variant="subtitle2">Components in breakdown ({Object.keys(invoice.componentBreakdown).length}):</Typography>
                  <Box component="ul" sx={{ pl: 2, mb: 0 }}>
                    {Object.entries(invoice.componentBreakdown).map(([cid, details]) => (
                      <li key={cid}>
                        <Typography variant="body2">
                          <strong>{details.label || cid}</strong> — {invoice.currency} {Number(details.cost || 0).toFixed(2)} ({Number(details.units_used || 0)} {details.unit_label || ''})
                        </Typography>
                      </li>
                    ))}
                  </Box>
                </Box>
              )}

              <Paper sx={{ mt: 3, p: 2, backgroundColor: '#ea922f', color: '#fff', textAlign: 'center', borderRadius: 1 }}>
                <Typography variant="h6">Total Amount Due</Typography>
                <Typography variant="h4">{invoice.currency} {Number(invoice.totalCost).toFixed(2)}</Typography>
              </Paper>

              <Paper sx={{ mt: 2, p: 2, backgroundColor: '#fff3e0', textAlign: 'center', borderRadius: 1, border: '1px solid #ea922f' }}>
                <Typography variant="subtitle1">Money Saved</Typography>
                <Typography variant="h5">{invoice.currency} {Number(invoice.savings || 0).toFixed(2)}</Typography>
              </Paper>

              <Paper sx={{ mt: 2, p: 2, backgroundColor: '#fff3e0', textAlign: 'center', borderRadius: 1, border: '1px solid #ea922f' }}>
                <Typography variant="subtitle1">Efficiency</Typography>
                <Typography variant="h5">{Number(invoice.efficiency || 0)}%</Typography>
              </Paper>

              <Box sx={{ mt: 3, textAlign: 'center' }}>
                <Button variant="contained" sx={{ backgroundColor: '#ea922f', '&:hover': { backgroundColor: '#d47f22' }, px: 3, py: 1.5 }} onClick={handleViewAnalysis} startIcon={<BarChart3 />}>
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

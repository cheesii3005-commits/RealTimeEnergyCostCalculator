import React, { useState, useEffect } from 'react';
import { Box, Button, Typography, Paper, Stack, TextField, Alert } from '@mui/material';
import { useNavigate } from 'react-router-dom';
import Navbar from '../components/Navbar';
import Footer from '../components/Footer';
import { Calculator, CheckCircle, BarChart3 } from 'lucide-react';
import { calculateInvoice } from '../utils/api';

export default function Invoice() {
  const navigate = useNavigate();
  const [customerId, setCustomerId] = useState('');
  const [tariffVersionId, setTariffVersionId] = useState('1'); // Default tariff version
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [invoice, setInvoice] = useState(null);
  const [error, setError] = useState('');
  const [isCalculating, setIsCalculating] = useState(false);
  const [progress, setProgress] = useState(0);

  // Initialize dates
  useEffect(() => {
    const today = new Date();
    const oneMonthAgo = new Date();
    oneMonthAgo.setMonth(today.getMonth() - 1);
    setStartDate(oneMonthAgo.toISOString().split('T')[0]);
    setEndDate(today.toISOString().split('T')[0]);
  }, []);

  const handleCalculate = async () => {
    setError('');
    setInvoice(null);
    setProgress(0);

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
      // Call the backend calculation endpoint
      const result = await calculateInvoice(
        customerId,
        tariffVersionId,
        startDate,
        endDate
      );

      // Update progress to 100%
      setProgress(100);

      // Transform the backend response to match the frontend format
      const usageBreakdown = [];
      
      // Add peak/off-peak usage if available
      if (result.peak_usage > 0 || result.off_peak_usage > 0) {
        if (result.peak_usage > 0) {
          usageBreakdown.push({
            period: 'Peak Hours',
            units: result.peak_usage,
            rate: 0, // Rate will be calculated from breakdown
            cost: 0, // Will be calculated from breakdown
            color: 'bg-orange-100 border-orange-300'
          });
        }
        if (result.off_peak_usage > 0) {
          usageBreakdown.push({
            period: 'Off-Peak',
            units: result.off_peak_usage,
            rate: 0, // Rate will be calculated from breakdown
            cost: 0, // Will be calculated from breakdown
            color: 'bg-orange-50 border-orange-200'
          });
        }
      }

      setInvoice({
        customerId,
        customerName: `Customer ${customerId.toUpperCase()}`,
        totalUnits: result.total_usage || 0,
        totalCost: result.total_cost || 0,
        currency: result.units || 'AUD',
        billingPeriod: `${startDate} to ${endDate}`,
        usageBreakdown: usageBreakdown,
        componentBreakdown: result.breakdown || {},
        savings: result.savings || 0,
        efficiency: result.efficiency || 85,
        calcRunId: result.calc_run_id
      });

    } catch (error) {
      console.error('Calculation error:', error);
      setError(`Calculation failed: ${error.message}`);
    } finally {
      setIsCalculating(false);
    }
  };

  const handleViewAnalysis = () => {
    // Store invoice data in sessionStorage to pass to analysis page
    sessionStorage.setItem('invoiceData', JSON.stringify(invoice));
    navigate('/Analysis');
  };

  return (
    <Box display="flex" flexDirection="column" minHeight="100vh">
      <Navbar />

      <Box
        sx={{
          backgroundColor: '#f4f4f4',
          flexGrow: 1,
          px: 2,
          py: 10,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
        }}
      >
        <Typography variant="h4" gutterBottom>
          Calculate Invoice
        </Typography>
        <Typography variant="body1" color="text.secondary" gutterBottom>
          Enter customer details to run an invoice calculation using the saved tariff.
        </Typography>

        <Paper elevation={3} sx={{ p: 4, width: '100%', maxWidth: 600, position: 'relative' }}>
          <TextField
            fullWidth
            label="Customer ID"
            value={customerId}
            onChange={(e) => setCustomerId(e.target.value)}
            sx={{ mb: 2 }}
          />
          
          <TextField
            fullWidth
            label="Tariff Version ID"
            type="number"
            value={tariffVersionId}
            onChange={(e) => setTariffVersionId(e.target.value)}
            sx={{ mb: 2 }}
          />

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

          {isCalculating && (
            <Box sx={{ mb: 2 }}>
              <Box sx={{ display: 'flex', justifyContent: 'space-between', mb: 1 }}>
                <Typography variant="body2" color="text.secondary">Processing calculation...</Typography>
                <Typography variant="body2" color="orange">{progress}%</Typography>
              </Box>
              <Box sx={{ width: '100%', bgcolor: '#ddd', borderRadius: 1, height: 10 }}>
                <Box
                  sx={{
                    width: `${progress}%`,
                    height: '100%',
                    bgcolor: 'orange',
                    borderRadius: 1,
                    transition: 'width 0.3s ease'
                  }}
                />
              </Box>
            </Box>
          )}

          <Stack direction="row" spacing={2} justifyContent="center">
            <Button
              variant="contained"
              sx={{ backgroundColor: '#ea922f', '&:hover': { backgroundColor: '#d47f22' } }}
              onClick={handleCalculate}
              disabled={isCalculating}
              startIcon={<Calculator />}
            >
              {isCalculating ? 'Calculating...' : 'Calculate'}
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
              <Typography>Total Units: {invoice.totalUnits.toFixed(2)} kWh</Typography>

              <Box sx={{ mt: 2 }}>
                <Typography variant="subtitle1" gutterBottom>Usage Breakdown:</Typography>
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
                        {item.units.toFixed(2)} kWh
                      </Typography>
                    </Box>
                    <Typography fontWeight="bold">{item.units.toFixed(2)} kWh</Typography>
                  </Box>
                ))}
              </Box>

              {invoice.componentBreakdown && Object.keys(invoice.componentBreakdown).length > 0 && (
                <Box sx={{ mt: 3 }}>
                  <Typography variant="subtitle1" gutterBottom>Component Breakdown:</Typography>
                  {Object.entries(invoice.componentBreakdown).map(([componentId, details], index) => (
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
                        <Typography variant="body2" fontWeight="bold">{componentId}</Typography>
                        <Typography variant="body2" color="text.secondary">
                          {details.units_used} {details.unit_label}
                        </Typography>
                      </Box>
                      <Typography fontWeight="bold">${details.cost.toFixed(2)}</Typography>
                    </Box>
                  ))}
                </Box>
              )}

              <Paper sx={{ mt: 3, p: 2, backgroundColor: '#ea922f', color: '#fff', textAlign: 'center', borderRadius: 1 }}>
                <Typography variant="h6">Total Amount Due</Typography>
                <Typography variant="h4">{invoice.currency} {invoice.totalCost.toFixed(2)}</Typography>
              </Paper>

              <Paper sx={{ mt: 2, p: 2, backgroundColor: '#fff3e0', textAlign: 'center', borderRadius: 1, border: '1px solid #ea922f' }}>
                <Typography variant="subtitle1">Money Saved</Typography>
                <Typography variant="h5">${invoice.savings.toFixed(2)}</Typography>
              </Paper>

              <Paper sx={{ mt: 2, p: 2, backgroundColor: '#fff3e0', textAlign: 'center', borderRadius: 1, border: '1px solid #ea922f' }}>
                <Typography variant="subtitle1">Efficiency</Typography>
                <Typography variant="h5">{invoice.efficiency}%</Typography>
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
        </Paper>
      </Box>
      <Footer />
    </Box>
  );
}

import React, { useState, useEffect } from 'react';
import { Box, Button, Typography, Paper, Stack, TextField, Alert, CircularProgress, Card, CardContent, Divider } from '@mui/material';
import Navbar from '../components/Navbar';
import Footer from '../components/Footer';
import { useNavigate } from 'react-router-dom';

export default function ProcessData() {
  const navigate = useNavigate();

  const [currentStep, setCurrentStep] = useState(0);
  const [provider, setProvider] = useState('');
  const [customProvider, setCustomProvider] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [userName, setUserName] = useState('');

  const [isOtherSelected, setIsOtherSelected] = useState(false);
  const [loading, setLoading] = useState(false);
  const [results, setResults] = useState(null);
  const [error, setError] = useState('');

  // Initialize dates
  useEffect(() => {
    const today = new Date();
    const oneMonthAgo = new Date();
    oneMonthAgo.setMonth(today.getMonth() - 1);
    setStartDate(oneMonthAgo.toISOString().split('T')[0]);
    setEndDate(today.toISOString().split('T')[0]);
  }, []);

  const handleCalculate = () => {
    if (!provider || (provider === 'Other' && !customProvider) || !startDate || !endDate || !userName) {
      setError('Please fill all required fields.');
      return;
    }
    setError('');
    setLoading(true);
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

      // Generate a random customer ID
      const customerId = Math.floor(Math.random() * 90000) + 10000;

      setResults({
        customerId,
        usage,
        unitPrice,
        charges,
        lossFactor,
        totalExGST,
        total,
        providerDisplay: provider === 'Other' ? customProvider : provider,
        formattedPeriod: `${sDate.toLocaleDateString()} - ${eDate.toLocaleDateString()}`,
        // Calculate breakdown
        // Calculate breakdown similar to the screenshot
        peakUsage: Math.round(usage * 0.4), // 40% peak
        offPeakUsage: Math.round(usage * 0.6), // 60% off-peak
        peakRate: 0.35,
        offPeakRate: 0.22,
        moneySaved: Math.round(Math.random() * 50 + 10) // Random savings between $10-60
      });
      setLoading(false);
      setCurrentStep(5);
    }, 1500);
  };

  const providers = ['Origin Energy', 'AGL', 'Energy Australia', 'Other'];

  const renderStepContent = () => {
    switch (currentStep) {
      case 0: // Provider selection
        return (
          <Paper elevation={3} sx={{ p: 4, width: '100%', maxWidth: 600, textAlign: 'center' }}>
            <Typography variant="h6" gutterBottom>
              Who's your provider?
            </Typography>
            <Stack direction="row" spacing={2} justifyContent="center" sx={{ flexWrap: 'wrap', mb: 2 }}>
              {providers.map((p) => (
                <Button
                  key={p}
                  variant={provider === p ? 'contained' : 'outlined'}
                  color="warning"
                  onClick={() => {
                    setProvider(p);
                    setIsOtherSelected(p === 'Other');
                  }}
                  sx={{ m: 1 }}
                >
                  {p === 'Other' ? 'Other +' : p}
                </Button>
              ))}
            </Stack>
            {isOtherSelected && (
              <TextField
                label="Enter provider"
                value={customProvider}
                onChange={(e) => setCustomProvider(e.target.value)}
                fullWidth
                sx={{ mb: 2 }}
              />
            )}
            <Stack direction="row" spacing={2} justifyContent="center">
              <Button variant="outlined" color="warning" onClick={() => setCurrentStep(0)}>
                Back
              </Button>
              <Button
                variant="contained"
                color="warning"
                onClick={() => setCurrentStep(1)}
                disabled={!provider || (provider === 'Other' && !customProvider)}
              >
                Next
              </Button>
            </Stack>
          </Paper>
        );

      case 1: // Start Date
        return (
          <Paper elevation={3} sx={{ p: 4, width: '100%', maxWidth: 600, textAlign: 'center' }}>
            <Typography variant="h6" gutterBottom>
              Select Start Date
            </Typography>
            <TextField
              type="date"
              label="Start Date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              fullWidth
              sx={{ mb: 2 }}
            />
            <Stack direction="row" spacing={2} justifyContent="center">
              <Button variant="outlined" color="warning" onClick={() => setCurrentStep(0)}>
                Back
              </Button>
              <Button variant="contained" color="warning" onClick={() => setCurrentStep(2)} disabled={!startDate}>
                Next
              </Button>
            </Stack>
          </Paper>
        );

      case 2: // End Date
        return (
          <Paper elevation={3} sx={{ p: 4, width: '100%', maxWidth: 600, textAlign: 'center' }}>
            <Typography variant="h6" gutterBottom>
              Select End Date
            </Typography>
            <TextField
              type="date"
              label="End Date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              fullWidth
              sx={{ mb: 2 }}
            />
            <Stack direction="row" spacing={2} justifyContent="center">
              <Button variant="outlined" color="warning" onClick={() => setCurrentStep(1)}>
                Back
              </Button>
              <Button variant="contained" color="warning" onClick={() => setCurrentStep(3)} disabled={!endDate}>
                Next
              </Button>
            </Stack>
          </Paper>
        );

      case 3: // User Name
        return (
          <Paper elevation={3} sx={{ p: 4, width: '100%', maxWidth: 600, textAlign: 'center' }}>
            <Typography variant="h6" gutterBottom>
              Enter Your Name
            </Typography>
            <TextField
              label="Name"
              value={userName}
              onChange={(e) => setUserName(e.target.value)}
              fullWidth
              sx={{ mb: 2 }}
            />
            <Stack direction="row" spacing={2} justifyContent="center">
              <Button variant="outlined" color="warning" onClick={() => setCurrentStep(2)}>
                Back
              </Button>
              <Button variant="contained" color="warning" onClick={handleCalculate} disabled={!userName}>
                Calculate
              </Button>
            </Stack>
          </Paper>
        );

      case 4: // Loading
        return (
          <Paper elevation={3} sx={{ p: 4, width: '100%', maxWidth: 600, textAlign: 'center' }}>
            <CircularProgress color="warning" />
            <Typography sx={{ mt: 2 }}>Crunching your numbers...</Typography>
          </Paper>
        );

      case 5: // Enhanced Results
        return (
          <Box sx={{ width: '100%', maxWidth: 500 }}>
            {results && (
              <Stack spacing={3}>
                {/* Header Information */}
                <Card elevation={2} sx={{ backgroundColor: '#fff' }}>
                  <CardContent sx={{ pb: 2 }}>
                    <Typography variant="body1" sx={{ fontWeight: 500, mb: 0.5 }}>
                      Customer ID: {results.customerId}
                    </Typography>
                    <Typography variant="body1" sx={{ fontWeight: 500, mb: 0.5 }}>
                      Billing Period: {results.formattedPeriod}
                    </Typography>
                    <Typography variant="body1" sx={{ fontWeight: 500 }}>
                      Total Units: {results.usage} kWh
                    </Typography>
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
        <Typography variant="h4" align="center" gutterBottom>
          Instant Energy Cost Calculations
        </Typography>
        {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}
        {renderStepContent()}
      </Box>
      <Footer />
    </Box>
  );
}

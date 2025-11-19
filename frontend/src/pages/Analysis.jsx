import React, { useState, useEffect, useRef } from "react";
import { Bar, Pie, Line } from "react-chartjs-2"; // ← ✅ Added Line
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  BarElement,
  ArcElement,
  LineElement,
  PointElement,
  Tooltip,
  Legend,
  Title,
  Filler
} from "chart.js";
import {
  Container,
  Typography,
  Paper,
  Box,
  ThemeProvider,
  createTheme,
  Grid,
  MenuItem,
  Select,
  InputLabel,
  FormControl,
  Button
} from "@mui/material";
import Navbar from '../components/Navbar';
import Footer from '../components/Footer';
import { previewCalculate, runCalculateAndStore } from '../utils/api';

ChartJS.register(
  CategoryScale,
  LinearScale,
  BarElement,
  ArcElement,
  LineElement,
  PointElement,
  Tooltip,
  Legend,
  Title, 
  Filler
);

const theme = createTheme({
  palette: {
    background: {
      default: "#e6f4ff",
    },
    primary: { main: "#007bff" },
    secondary: { main: "#43A047" },
  },
  typography: {
    fontFamily: "'Inter', 'Roboto', sans-serif",
    h1: { fontWeight: 700 },
    h5: { fontWeight: 600 },
  },
});

export default function Analysis() {
  const customer_id = Number(localStorage.getItem('demo_customer_id'));
  const start = localStorage.getItem('demo_start');
  const end = localStorage.getItem('demo_end');
  const tariff_version_id = /* derive from app state / selection - fallback e.g. 2 */ Number(localStorage.getItem('selected_tariff_version') || 2);
  const plan_name = localStorage.getItem('selected_plan') || null;

  const [timePeriod, setTimePeriod] = useState("monthly");
  const [provider, setProvider] = useState("all");
  const [chargeType, setChargeType] = useState("all");
  const [invoiceData, setInvoiceData] = useState(null);
  const [useInvoiceData, setUseInvoiceData] = useState(false);
  const [preview, setPreview] = useState(null);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [invoice, setInvoice] = useState(null);
  const pollingRef = useRef(null);
  const [accumSeries, setAccumSeries] = useState([]); // array of { t: ISO, value: number }

  // Helper: safely format numbers for display and tooltips
  function fmtNumber(value, digits = 2) {
    if (value === null || value === undefined) return '—';
    const n = Number(value);
    if (Number.isFinite(n)) return n.toFixed(digits);
    return '—';
  }

  // Helper: extract numeric value from ChartJS tooltip context
  function parsedValueFromContext(context) {
    // ChartJS context.parsed may be number or object {x,y}
    const p = context?.parsed;
    if (p === undefined || p === null) return 0;
    if (typeof p === 'number') return p;
    if (typeof p === 'object') return (p.y ?? p.x ?? 0);
    return Number(p) || 0;
  }

  function generateAccumulativeUsageChart(accumSeriesState) {
  const labels = (accumSeriesState || []).map(s => new Date(s.t).toLocaleTimeString());
  const data = (accumSeriesState || []).map(s => s.value || 0);
  return {
    labels,
    datasets: [
      {
        label: 'Accumulated usage (kWh)',
        data,
        borderColor: "#007bff",
        backgroundColor: "rgba(0,123,255,0.12)",
        fill: true,
        tension: 0.2,
        pointRadius: 2
      },
    ],
  };
}
  const baseData = {
  VIC_Peak: 6107.14,
  VIC_Off_Peak: 3747.81,
  LRECs: 958.17,
  VEECs: 1371.47,
  SRECs: 837.99,
  LLVT2_Peak_Energy: 1405.13,
  LLVT2_Off_Peak_Energy: 1717.56,
  LLVT2_Peak_Demand: 3062.4,
  LLVT2_Summer_Incentive_Demand: 2315.28,
  AEMO_Market_Fee: 0.02,
  AEMO_Anicallry_Fee_UFE: 21.32,
  AEMO_Market_Fee_Daily: 39.07,
  Meter_Charge: 196.72,
};

  // Function to get data based on whether we're using invoice data or base data
  const getDataForVisualization = () => {
    if (useInvoiceData && invoiceData) {
      // prefer the componentBreakdown (backend -> frontend)
      if (invoiceData.componentBreakdown && Object.keys(invoiceData.componentBreakdown).length > 0) {
        const mapped = Object.entries(invoiceData.componentBreakdown).reduce((acc, [key, value]) => {
          // prefer explicit label if backend included it; otherwise derive a friendly label
          const label = (value && value.label) ? value.label : key.replace(/_/g, ' ');
          acc[label] = Number(value.cost || 0);
          return acc;
        }, {});
        return mapped;
      }

      // 2) if only usage breakdown is present, derive costs proportionally from totalCost
      const totalCost = Number(invoiceData.totalCost || 0);
      const usageArr = invoiceData.usageBreakdown || [];
      const totalUsage = usageArr.reduce((s, it) => s + Number(it.units || 0), 0);

      if (usageArr.length > 0 && totalUsage > 0 && totalCost > 0) {
        return Object.fromEntries(
          usageArr.map(item => {
            const cost = (Number(item.units || 0) / totalUsage) * totalCost;
            return [item.period || 'Usage', Number(cost || 0)];
          })
        );
      }

      // 3) If invoice exists but no breakdown and no usage (likely no meter data in selected dates),
      // return a zeroed structure so UI displays zeros and a friendly message.
      return { 'No Meter Data (selected dates)': 0 };
    }

    // 4) If not using invoice data (demo mode) return baseData numeric mapping
    return Object.fromEntries(Object.entries(baseData).map(([k, v]) => [k, Number(v || 0)]));
  };

  // Function to get usage data for peak/off-peak charts
  const getUsageDataForVisualization = () => {
    if (useInvoiceData && invoiceData) {
      return {
        VIC_Peak: invoiceData.usageBreakdown.find(item => item.period === 'Peak Hours')?.units || 0,
        VIC_Off_Peak: invoiceData.usageBreakdown.find(item => item.period === 'Off-Peak')?.units || 0,
      };
    }
    return {
      VIC_Peak: baseData.VIC_Peak,
      VIC_Off_Peak: baseData.VIC_Off_Peak,
    };
  };

  const currentData = getDataForVisualization();
  const labels = Object.keys(currentData);
  const values = labels.map((key) => currentData[key]);

  const colourScheme = [
    "#ea922f", "#ffcc80", "#4db6ac", "#9575cd", "#81c784",
    "#64b5f6", "#f06292", "#ba68c8", "#aed581", "#90caf9",
  ];

  const pieData = {
    labels,
    datasets: [
      {
        label: useInvoiceData ? "Invoice Cost Breakdown" : "Cost Breakdown",
        data: values,
        backgroundColor: labels.map((_, i) => colourScheme[i % colourScheme.length]),
        borderWidth: 1,
      },
    ],
  };

  const timeFrames = ["Jan", "Feb", "Mar", "Apr", "May"];

  const usageData = getUsageDataForVisualization();
  const peakOffPeakStackedData = {
    labels: timeFrames,
    datasets: [
      {
        label: "Peak",
        data: timeFrames.map(() => (usageData.VIC_Peak || 0) / timeFrames.length),
        backgroundColor: colourScheme[0],
        stack: "usage",
      },
      {
        label: "Off-Peak",
        data: timeFrames.map(() => (usageData.VIC_Off_Peak || 0) / timeFrames.length),
        backgroundColor: colourScheme[1],
        stack: "usage",
      },
    ],
  };

  const peakOffPeakOptions = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: { position: "top" },
      title: { display: true, text: "Peak vs Off-Peak Consumption Over Time" },
      tooltip: {
        callbacks: {
          label: (context) => `${context.dataset.label}: ${context.parsed.y}`,
        },
      },
    },
    scales: {
      x: { stacked: true },
      y: { stacked: true, beginAtZero: true, suggestedMax: 2200 },
    },
  };

  const groupedBarData = {
    labels: useInvoiceData ? Object.keys(currentData) : ["VIC_Peak", "VIC_Off_Peak", "LRECs", "VEECs", "SRECs", "LLVT2_Peak_Energy", "LLVT2_Off_Peak_Energy", "LLVT2_Peak_Demand", "LLVT2_Summer_Incentive_Demand"],
    datasets: useInvoiceData ? [
      {
        label: "Invoice Cost Breakdown",
        data: Object.values(currentData),
        backgroundColor: Object.keys(currentData).map((_, i) => colourScheme[i % colourScheme.length]),
      },
    ] : [
      {
        label: "Shell",
        data: [6107.14, 3747.81, 958.17, 1371.47, 837.99, 1405.13, 1717.56, 3062.4, 2315.28],
        backgroundColor: colourScheme[0],
      },
      {
        label: "Origin",
        data: [6107.14 * 0.9, 3747.81 * 0.9, 958.17 * 0.9, 1371.47 * 0.9, 837.99 * 0.9, 1405.13 * 0.9, 1717.56 * 0.9, 3062.4 * 0.9, 2315.28 * 0.9],
        backgroundColor: colourScheme[1],
      },
      {
        label: "AGL",
        data: [6107.14 * 1.1, 3747.81 * 1.1, 958.17 * 1.1, 1371.47 * 1.1, 837.99 * 1.1, 1405.13 * 1.1, 1717.56 * 1.1, 3062.4 * 1.1, 2315.28 * 1.1],
        backgroundColor: colourScheme[2],
      },
    ],
  };

  const groupedBarOptions = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: { position: "top" },
      title: { display: true, text: "Provider Cost Comparison" },
      tooltip: {
        callbacks: {
          label: (context) => {
            const val = parsedValueFromContext(context);
            return `${context.dataset.label}: $${fmtNumber(val, 2)}`;
          },
        },
      },
    },
    scales: {
      x: {
        ticks: { maxRotation: 75, minRotation: 45 },
      },
      y: {
        beginAtZero: true,
      },
    },
    layout: {
      padding: { left: 10, right: 10, top: 10, bottom: 10 },
    },
  };

  const timeframesByPeriod = {
    monthly: ["Jan", "Feb", "Mar", "Apr", "May", "Jun"],
    quarterly: ["Q1", "Q2", "Q3", "Q4"],
    yearly: ["2021", "2022", "2023", "2024"],
  };

  const providerMultiplier = {
    shell: 1,
    origin: 0.9,
    agl: 1.1,
    all: 1,
  };

  const energyKeys = [
    "VIC_Peak",
    "VIC_Off_Peak",
    "LLVT2_Peak_Energy",
    "LLVT2_Off_Peak_Energy",
  ];

  const generateLineChartData = () => {
    const labels = timeframesByPeriod[timePeriod];
    const multiplier = providerMultiplier[provider] || 1;

    let total;
    if (useInvoiceData && invoiceData) {
      // For invoice data, use the total cost
      total = invoiceData.totalCost * multiplier;
    } else {
      // For demo data, use the current data
      total = Object.entries(currentData)
        .filter(([key]) => chargeType === "all" || (chargeType === "energy" && energyKeys.includes(key)))
        .reduce((sum, [key, val]) => sum + val, 0) * multiplier;
    }

    const perStep = total / labels.length;
    const data = labels.map(() => perStep);

    return {
      labels,
      datasets: [
        {
          label: useInvoiceData ? "Invoice Energy Cost" : "Total Energy Cost",
          data,
          borderColor: "#ea922f",
          backgroundColor: "rgba(234,146,47,0.2)",
          tension: 0.3,
          pointRadius: 4,
          pointHoverRadius: 6,
          fill: true,
        },
      ],
    };
  };

  const lineChartOptions = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: { position: "top" },
      title: { display: true, text: "Total Energy Cost Over Time" },
      tooltip: {
        callbacks: {
          label: (context) => {
            const val = parsedValueFromContext(context);
            return `$${fmtNumber(val, 2)}`;
          },
        },
      },
    },
    scales: {
      y: {
        beginAtZero: true,
        suggestedMax: 4000,
      },
    },
  };

  async function fetchPreview() {
    try {
      setLoadingPreview(true);
      const res = await previewCalculate({ customer_id, tariff_version_id, start, end, plan_name });
      setPreview(res);
    } catch (err) {
      console.error('Preview error', err);
    } finally {
      setLoadingPreview(false);
    }
  }

useEffect(() => {
  const demoStarted = localStorage.getItem('demo_ingestion_started') === 'true';
  if (!customer_id || !demoStarted) return;

  let mounted = true;
  async function poll() {
    try {
      setLoadingPreview(true);
      const res = await previewCalculate({ customer_id, tariff_version_id, start, end, plan_name });
      if (!mounted) return;

      // update preview state
      setPreview(res);

      // update accumulative series using last known value
      const now = new Date().toISOString();
      const current = Number(res?.total_usage ?? 0);

      setAccumSeries(prev => {
        const lastVal = prev.length ? prev[prev.length - 1].value : null;
        if (prev.length === 0 || current !== lastVal) {
          // append new point, keep last 120 points
          return [...prev.slice(-119), { t: now, value: current }];
        }
        return prev;
      });

      // update invoiceData for charts (if preview provides totals/breakdown)
      if (res && res.total_usage !== undefined) {
        const shallow = {
          totalUnits: res.total_usage,
          totalCost: res.total_cost || 0,
          usageBreakdown: [
            { period: 'Peak Hours', units: res.peak_usage || 0 },
            { period: 'Off-Peak', units: res.off_peak_usage || 0 }
          ],
          componentBreakdown: res.breakdown || {},
          // defensive defaults for fields used in UI
          savings: res.savings ?? 0,
          efficiency: res.efficiency ?? 0
        };
        setInvoiceData(shallow);
        setUseInvoiceData(true);
      }
    } catch (err) {
      console.error('Preview fetch failed', err);
    } finally {
      if (mounted) setLoadingPreview(false);
    }
  }

  // initial poll + interval
  poll();
  pollingRef.current = setInterval(poll, 5000);
  return () => {
    mounted = false;
    if (pollingRef.current) clearInterval(pollingRef.current);
  };
}, [customer_id, tariff_version_id, plan_name]);


  async function handleCalculateInvoice() {
    try {
      const res = await runCalculateAndStore({
        customer_id,
        tariff_version_id,
        start,
        end,
        force: true,
        plan_name,
        demo_live: true
      });
      // runs returns calc_run_id, invoice_id and result
      setInvoice({ id: res.invoice_id, ...res });
      // optionally refresh preview immediately
      fetchPreview();
      alert('Invoice created (id=' + res.invoice_id + ')');
    } catch (err) {
      console.error(err);
      alert('Calculate failed: ' + err.message);
    }
  }

  return (
    <ThemeProvider theme={theme}>
      <Navbar />
      <Container
        disableGutters
        maxWidth={false}
        sx={{
          minHeight: "100vh",
          width: "100%",
          backgroundColor: "#f4f4f4",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          py: 4,
        }}
      >
        <Box sx={{ width: "100%", flexGrow: 1, display: "flex", flexDirection: "column", justifyContent: "center", pb: 6 }}>
          <Box sx={{ textAlign: "center", mb: 4 }}>
            <Typography variant="h3" gutterBottom>
              {useInvoiceData ? "Invoice Analysis Dashboard" : "Energy Analytics Dashboard"}
            </Typography>
            <Typography variant="subtitle1" color="text.secondary">
              {useInvoiceData && invoiceData && (
                <Box sx={{ mt: 2, display: 'flex', justifyContent: 'center', gap: 1 }}>
                  <Button
                    size="small"
                    variant="outlined"
                    onClick={() => {
                      localStorage.removeItem('invoiceData');
                      localStorage.removeItem('invoice');
                      localStorage.removeItem('analysisData');
                      sessionStorage.removeItem('invoiceData');
                      sessionStorage.removeItem('invoice');
                      sessionStorage.removeItem('analysisData');
                      setInvoiceData(null);
                      setUseInvoiceData(false);
                      console.log('[Analysis] Cleared persisted invoice from storage');
                    }}
                  >
                    Clear persisted invoice
                  </Button>
                </Box>
              )}
            </Typography>
            {useInvoiceData && invoiceData && (Number(invoiceData.totalUnits || 0) === 0 || Number(invoiceData.totalCost || 0) === 0) && (
              <Box sx={{ mt: 2, p: 2, backgroundColor: '#fff3f0', borderRadius: 1, border: '1px solid #ffcccb' }}>
                <Typography color="error">No meter data found for the selected date range — charts show zeroed results. Try a different date range or load meter data for this customer.</Typography>
              </Box>
            )}
            {useInvoiceData && invoiceData && (
              <Box sx={{ mt: 2, p: 2, backgroundColor: '#fff3e0', borderRadius: 1, border: '1px solid #ea922f' }}>
                <Typography variant="h6" color="text.primary">
                  Total Cost: ${fmtNumber(invoiceData.totalCost, 2)} | Total Units: {fmtNumber(invoiceData.totalUnits, 2)} kWh
                </Typography>
                <Typography variant="body2" color="text.secondary">
                  Savings: ${fmtNumber(invoiceData.savings, 2)} | Efficiency: {fmtNumber(invoiceData.efficiency, 2)}%
                </Typography>
              </Box>
            )}
          </Box>

          {/* ⬇️ Drop-down filters */}
          <Grid container spacing={3} justifyContent="center" sx={{ mb: 4 }}>
            <Grid item>
              <FormControl size="small">
                <InputLabel>Time Period</InputLabel>
                <Select value={timePeriod} label="Time Period" onChange={(e) => setTimePeriod(e.target.value)}>
                  <MenuItem value="monthly">Monthly</MenuItem>
                  <MenuItem value="quarterly">Quarterly</MenuItem>
                  <MenuItem value="yearly">Yearly</MenuItem>
                </Select>
              </FormControl>
            </Grid>
            <Grid item>
              <FormControl size="small">
                <InputLabel>Provider</InputLabel>
                <Select value={provider} label="Provider" onChange={(e) => setProvider(e.target.value)}>
                  <MenuItem value="all">All</MenuItem>
                  <MenuItem value="shell">Shell</MenuItem>
                  <MenuItem value="origin">Origin</MenuItem>
                  <MenuItem value="agl">AGL</MenuItem>
                </Select>
              </FormControl>
            </Grid>
            <Grid item>
              <FormControl size="small">
                <InputLabel>Charge Type</InputLabel>
                <Select value={chargeType} label="Charge Type" onChange={(e) => setChargeType(e.target.value)}>
                  <MenuItem value="all">All</MenuItem>
                  <MenuItem value="energy">Energy</MenuItem>
                  <MenuItem value="demand">Demand</MenuItem>
                  <MenuItem value="ancillary">Ancillary</MenuItem>
                </Select>
              </FormControl>
            </Grid>
          </Grid>

          
          <Grid container spacing={4} justifyContent="center" sx={{ mb: 4 }}>
            <Grid item xs={12} md={8}>
              <Paper sx={{ p: 3, backgroundColor: "#f4f4f4", border: "2px solid #ea922f", borderRadius: 2 }}>
                <Typography variant="h5" gutterBottom>
                  Accumulated Usage (live)
                </Typography>
                <Box sx={{ height: 240, px: 0, py: 2 }}>
                  <Line data={generateAccumulativeUsageChart(accumSeries)} options={{
                    responsive: true, maintainAspectRatio: false,
                    plugins: { legend: { position: "top" }, title: { display: true, text: "Accumulated usage (kWh) — live" } },
                    scales: { y: { beginAtZero: true } }
                  }} />
                </Box>
              </Paper>
            </Grid>

            <Grid item xs={12} md={4}>
              <Paper sx={{ p: 3, backgroundColor: "#f4f4f4", border: "2px solid #ea922f", borderRadius: 2 }}>
                <Typography variant="h5" gutterBottom>
                  {useInvoiceData ? "Invoice Energy Cost Over Time" : "Total Energy Cost Over Time"}
                </Typography>
                <Box sx={{ height: 200, px: 0, py: 2 }}>
                  <Line data={generateLineChartData()} options={lineChartOptions} />
                </Box>
              </Paper>
            </Grid>
          </Grid>


          <Grid container spacing={4} justifyContent="center">
            <Grid item xs={12} lg={4}>
              <Paper sx={{ p: 3, height: "100%", backgroundColor: "#f4f4f4", border: "2px solid #ea922f", borderRadius: 2 }}>
                <Typography variant="h5" gutterBottom>
                  {useInvoiceData ? "Invoice Cost Breakdown" : "Cost Breakdown by Charge Type"}
                </Typography>
                <Box sx={{ height: 400, p: 2 }}>
                  <Pie data={pieData} options={{
                    maintainAspectRatio: false,
                    plugins: {
                      tooltip: {
                        callbacks: {
                          label: (context) => {
                            const label = context.label || "";
                            const rawVal = Array.isArray(context.parsed) ? context.parsed[1] : (context.parsed ?? context.raw ?? 0);
                            return `${label}: $${fmtNumber(rawVal, 2)}`;
                          },
                        },
                      },
                    }}} />
                </Box>
              </Paper>
            </Grid>

            <Grid item xs={12} lg={4}>
              <Paper sx={{ p: 3, height: "100%", backgroundColor: "#f4f4f4", border: "2px solid #ea922f", borderRadius: 2 }}>
                <Typography variant="h5" gutterBottom>
                  {useInvoiceData ? "Invoice Data Breakdown" : "Provider Cost Comparison"}
                </Typography>
                <Box sx={{ height: 400, p: 2 }}>
                  <Bar data={groupedBarData} options={groupedBarOptions} />
                </Box>
              </Paper>
            </Grid>

            <Grid item xs={12} lg={4}>
              <Paper sx={{ p: 3, height: "100%", backgroundColor: "#f4f4f4", border: "2px solid #ea922f", borderRadius: 2 }}>
                <Typography variant="h5" gutterBottom>
                  {useInvoiceData ? "Invoice Peak vs Off-Peak" : "Peak vs Off-Peak Over Time"}
                </Typography>
                <Box sx={{ height: 400, p: 2 }}>
                  <Bar data={peakOffPeakStackedData} options={peakOffPeakOptions} />
                </Box>
              </Paper>
            </Grid>

          </Grid>
        </Box>
      </Container>
      <Footer />
    </ThemeProvider>
  );
}

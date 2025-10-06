import React, { useState } from "react";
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
} from "@mui/material";
import Navbar from '../components/Navbar';
import Footer from '../components/Footer';

ChartJS.register(
  CategoryScale,
  LinearScale,
  BarElement,
  ArcElement,
  LineElement,
  PointElement,
  Tooltip,
  Legend,
  Title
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
  const [timePeriod, setTimePeriod] = useState("monthly");
  const [provider, setProvider] = useState("all");
  const [chargeType, setChargeType] = useState("all");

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

  const labels = Object.keys(baseData);
  const values = labels.map((key) => baseData[key]);

  const colourScheme = [
    "#ea922f", "#ffcc80", "#4db6ac", "#9575cd", "#81c784",
    "#64b5f6", "#f06292", "#ba68c8", "#aed581", "#90caf9",
  ];

  const pieData = {
    labels,
    datasets: [
      {
        label: "Cost Breakdown",
        data: values,
        backgroundColor: labels.map((_, i) => colourScheme[i % colourScheme.length]),
        borderWidth: 1,
      },
    ],
  };

  const timeFrames = ["Jan", "Feb", "Mar", "Apr", "May"];

  const peakOffPeakStackedData = {
    labels: timeFrames,
    datasets: [
      {
        label: "Peak",
        data: timeFrames.map(() => baseData.VIC_Peak / timeFrames.length),
        backgroundColor: colourScheme[0],
        stack: "usage",
      },
      {
        label: "Off-Peak",
        data: timeFrames.map(() => baseData.VIC_Off_Peak / timeFrames.length),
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
    labels: ["VIC_Peak", "VIC_Off_Peak", "LRECs", "VEECs", "SRECs", "LLVT2_Peak_Energy", "LLVT2_Off_Peak_Energy", "LLVT2_Peak_Demand", "LLVT2_Summer_Incentive_Demand"],
    datasets: [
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
          label: (context) => `${context.dataset.label}: $${context.parsed.y.toFixed(2)}`,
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

    const total = Object.entries(baseData)
      .filter(([key]) => chargeType === "all" || (chargeType === "energy" && energyKeys.includes(key)))
      .reduce((sum, [key, val]) => sum + val, 0) * multiplier;

    const perStep = total / labels.length;
    const data = labels.map(() => perStep);

    return {
      labels,
      datasets: [
        {
          label: "Total Energy Cost",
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
          label: (context) => `$${context.parsed.y.toFixed(2)}`,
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
            <Typography variant="h3" gutterBottom>Energy Analytics Dashboard</Typography>
            <Typography variant="subtitle1" color="text.secondary">
              Monitor your energy consumption in real-time and optimise your usage patterns with detailed cost breakdowns and actionable insights.
            </Typography>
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
            <Grid item xs={12}>
              <Paper sx={{ p: 3, backgroundColor: "#f4f4f4", border: "2px solid #ea922f", borderRadius: 2 }}>
                <Typography variant="h5" gutterBottom>Total Energy Cost Over Time</Typography>
                <Box sx={{ height: 200, px: 0, py: 2 }}>
                  <Line data={generateLineChartData()} options={lineChartOptions} />
                </Box>
              </Paper>
            </Grid>
          </Grid>

          <Grid container spacing={4} justifyContent="center">
            <Grid item xs={12} lg={4}>
              <Paper sx={{ p: 3, height: "100%", backgroundColor: "#f4f4f4", border: "2px solid #ea922f", borderRadius: 2 }}>
                <Typography variant="h5" gutterBottom>Cost Breakdown by Charge Type</Typography>
                <Box sx={{ height: 400, p: 2 }}>
                  <Pie data={pieData} options={{
                    maintainAspectRatio: false,
                    plugins: {
                      tooltip: {
                        callbacks: {
                          label: (context) => {
                            const label = context.label || "";
                            const value = context.parsed;
                            return `${label}: $${value.toFixed(2)}`;
                          },
                        },
                      },
                    },
                  }} />
                </Box>
              </Paper>
            </Grid>

            <Grid item xs={12} lg={4}>
              <Paper sx={{ p: 3, height: "100%", backgroundColor: "#f4f4f4", border: "2px solid #ea922f", borderRadius: 2 }}>
                <Typography variant="h5" gutterBottom>Provider Cost Comparison</Typography>
                <Box sx={{ height: 400, p: 2 }}>
                  <Bar data={groupedBarData} options={groupedBarOptions} />
                </Box>
              </Paper>
            </Grid>

            <Grid item xs={12} lg={4}>
              <Paper sx={{ p: 3, height: "100%", backgroundColor: "#f4f4f4", border: "2px solid #ea922f", borderRadius: 2 }}>
                <Typography variant="h5" gutterBottom>Peak vs Off-Peak Over Time</Typography>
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

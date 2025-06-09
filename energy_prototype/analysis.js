 // Chart.js default configuration
        Chart.defaults.font.family = "'Segoe UI', Tahoma, Geneva, Verdana, sans-serif";
        Chart.defaults.color = '#666';

        // Color palette 
        const colors = {
            primary: '#1976d2',
            secondary: '#42a5f5',
            accent: '#81c784',
            warning: '#ffb74d',
            error: '#ef5350',
            success: '#66bb6a',
            info: '#29b6f6',
            light: '#e3f2fd',
            dark: '#0d47a1'
        };

        // Cost Breakdown Pie Chart
        const costBreakdownCtx = document.getElementById('costBreakdownChart').getContext('2d');
        new Chart(costBreakdownCtx, {
            type: 'doughnut',
            data: {
                labels: [
                    'VIC Peak', 'VIC Off-Peak', 'LRECs', 'VEECs', 'SRECs',
                    'LLVT2 Peak Energy', 'LLVT2 Off-Peak Energy', 'LLVT2 Peak Demand',
                    'LLVT2 Summer Incentive', 'AEMO Market Fee', 'AEMO Ancillary Fee',
                    'AEMO Market Fee Daily', 'Meter Charge'
                ],
                datasets: [{
                    data: [35, 25, 8, 6, 5, 4, 3, 3, 2, 2, 2, 3, 2],
                    backgroundColor: [
                        colors.primary, colors.secondary, colors.accent, colors.warning,
                        colors.error, colors.success, colors.info, '#ba68c8',
                        '#8d6e63', '#ff8a65', '#4db6ac', '#aed581', '#ffb74d'
                    ],
                    borderWidth: 2,
                    borderColor: '#fff'
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'bottom',
                        labels: {
                            padding: 15,
                            usePointStyle: true,
                            font: {
                                size: 11
                            }
                        }
                    },
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                return context.label + ': ' + context.parsed + '%';
                            }
                        }
                    }
                }
            }
        });

        // Provider Comparison Chart
        const providerCtx = document.getElementById('providerComparisonChart').getContext('2d');
        new Chart(providerCtx, {
            type: 'bar',
            data: {
                labels: [
                    'VIC Peak', 'VIC Off-Peak', 'LRECs', 'VEECs', 'SRECs',
                    'LLVT2 Peak Energy', 'LLVT2 Off-Peak Energy', 'LLVT2 Peak Demand',
                    'LLVT2 Summer Incentive'
                ],
                datasets: [
                    {
                        label: 'Shell',
                        data: [6200, 3800, 1000, 1400, 900, 1500, 1800, 3200, 2400],
                        backgroundColor: colors.primary,
                        borderRadius: 8,
                        borderSkipped: false,
                    },
                    {
                        label: 'Origin',
                        data: [5800, 3700, 950, 1300, 850, 1400, 1700, 3100, 2200],
                        backgroundColor: colors.accent,
                        borderRadius: 8,
                        borderSkipped: false,
                    },
                    {
                        label: 'AGL',
                        data: [6000, 3600, 980, 1200, 900, 1500, 1750, 3000, 2300],
                        backgroundColor: colors.warning,
                        borderRadius: 8,
                        borderSkipped: false,
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'top',
                        labels: {
                            usePointStyle: true,
                            padding: 20
                        }
                    }
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        grid: {
                            color: 'rgba(0,0,0,0.05)'
                        },
                        ticks: {
                            callback: function(value) {
                                return '$' + value;
                            }
                        }
                    },
                    x: {
                        grid: {
                            display: false
                        },
                        ticks: {
                            maxRotation: 45
                        }
                    }
                }
            }
        });

        // Peak vs Off-Peak Over Time Chart
        const peakOffPeakCtx = document.getElementById('peakOffPeakChart').getContext('2d');
        new Chart(peakOffPeakCtx, {
            type: 'bar',
            data: {
                labels: ['Jan', 'Feb', 'Mar', 'Apr', 'May'],
                datasets: [
                    {
                        label: 'Peak Consumption',
                        data: [1200, 1250, 1180, 1300, 1220],
                        backgroundColor: colors.accent,
                        borderRadius: 8,
                        borderSkipped: false,
                    },
                    {
                        label: 'Off-Peak Consumption',
                        data: [750, 700, 780, 720, 740],
                        backgroundColor: colors.error,
                        borderRadius: 8,
                        borderSkipped: false,
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'top',
                        labels: {
                            usePointStyle: true,
                            padding: 20
                        }
                    }
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        stacked: true,
                        grid: {
                            color: 'rgba(0,0,0,0.05)'
                        },
                        ticks: {
                            callback: function(value) {
                                return value + ' kWh';
                            }
                        }
                    },
                    x: {
                        stacked: true,
                        grid: {
                            display: false
                        }
                    }
                }
            }
        });

        // Filter functionality
        document.getElementById('timePeriod').addEventListener('change', function() {
            // Update charts based on time period
            console.log('Time period changed to:', this.value);
        });

        document.getElementById('provider').addEventListener('change', function() {
            // Update charts based on provider
            console.log('Provider changed to:', this.value);
        });

        document.getElementById('chargeType').addEventListener('change', function() {
            // Update charts based on charge type
            console.log('Charge type changed to:', this.value);
        });
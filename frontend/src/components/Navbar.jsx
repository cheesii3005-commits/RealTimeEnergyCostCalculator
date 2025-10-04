import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { AppBar, Toolbar, Typography, Tabs, Tab, Box } from '@mui/material';
import logo from '../assets/mainlogo.png';

function Navbar() {
    const location = useLocation();
    const tabValue =
        location.pathname === '/' ? 0 :
            location.pathname === '/dataupload' ? 1 :
                location.pathname === '/help' ? 2 :
                    false;

    const tabStyle = {
        minHeight: '100px',
        color: '#1b1b1b',
        fontWeight: '500',
        textTransform: 'uppercase',
        transition: 'color 0.3s ease',
        '&:hover': {
            color: '#ea922f',
            backgroundColor: 'transparent',
        },
        '&.Mui-selected': {
            color: '#1b1b1b',
        },
    };


    return (
        <AppBar
            position="static"
            elevation={0}
            sx={{
                backgroundColor: '#f4f4f4',
                borderBottom: '3px solid #ea922f',
                width: '100%',
            }}
        >

            <Toolbar>
                {/* Logo and Title */}
                <Box sx={{ display: 'flex', alignItems: 'center', flexGrow: 1 }}>
                    <img src={logo} alt="Logo" style={{ height: 80, marginRight: 12 }} />
                </Box>

                {/* Tabs */}
                <Tabs
                    value={tabValue}
                    sx={{
                        minHeight: '94px',
                        '& .MuiTabs-indicator': {
                            display: 'none',
                        },
                    }}
                >
                    <Tab label="Home" component={Link} to="/" sx={tabStyle} />
                    <Tab label="Upload Data" component={Link} to="/DataUpload" sx={tabStyle} />
                    <Tab label="Test Analysis" component={Link} to="/Analysis" sx={tabStyle} />
                    <Tab label="Upload Tariff" component={Link} to="/TariffUpload" sx={tabStyle} />
                </Tabs>
            </Toolbar>
        </AppBar>
    );
}

export default Navbar;

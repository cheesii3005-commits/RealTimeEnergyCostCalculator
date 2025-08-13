import React from 'react';
import { Box, Typography } from '@mui/material';

function Footer() {
    return (
        <Box
            component="footer"
            sx={{
                backgroundColor: '#f4f4f4',
                borderTop: '3px solid #ea922f',
                textAlign: 'center',
                py: 3,
            }}
        >

            <Typography variant="body2" color="text.secondary">
                © 2025 PIECHOWSKI ENERGY — ALL RIGHTS RESERVED.
            </Typography>
        </Box>
    );
}

export default Footer;

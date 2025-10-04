import React from 'react';
import { Box, Typography, Button, Stack } from '@mui/material';
import { Link } from 'react-router-dom';
import Navbar from '../components/Navbar';
import Footer from '../components/Footer';

function Home() {
  return (
    <Box display="flex" flexDirection="column" minHeight="100vh">
      <Navbar />
      <Box
        sx={{
          backgroundColor: '#f4f4f4',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          flex: 1,
          textAlign: 'center',
          px: 2,
          py: 6,
        }}
      >


        <Typography variant="h3" gutterBottom>
          Analyse Energy Costs Instantly, Optimise Your Energy Usage.
        </Typography>

        <Typography variant="h6" color="text.secondary" gutterBottom>
          Unlock the power of your energy data with our intuitive dashboard.
        </Typography>

        <Stack direction="row" spacing={2} mt={4}>
          <Button
            variant="contained"
            sx={{ backgroundColor: '#ea922f', '&:hover': { backgroundColor: '#1b1b1b' } }} component={Link} to="/DataUpload"
          >
            UPLOAD DATA
          </Button>
        </Stack>
      </Box>
      <Footer />
    </Box>
  );
}

export default Home;

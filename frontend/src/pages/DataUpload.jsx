import React, { useRef, useState } from 'react';
import { Box, Button, Typography, Paper, Stack } from '@mui/material';
import CloudUploadIcon from '@mui/icons-material/CloudUpload';
import { useNavigate } from 'react-router-dom';
import Navbar from '../components/Navbar';
import Footer from '../components/Footer';

export default function DataUpload() {
  const fileInputRef = useRef();
  const navigate = useNavigate();

  const [fileName, setFileName] = useState('');
  const [fileSize, setFileSize] = useState('');
  const [error, setError] = useState(false);

  const validExtensions = ['.csv', '.xlsx', '.xls'];

  const handleFile = (file) => {
    setError(false);
    if (!file) return;

    const extension = '.' + file.name.split('.').pop().toLowerCase();
    if (!validExtensions.includes(extension)) {
      setError(true);
      setFileName('');
      setFileSize('');
      return;
    }

    setFileName(file.name);

    let size = file.size;
    const units = ['Bytes', 'KB', 'MB', 'GB'];
    let unitIndex = 0;
    while (size > 1024 && unitIndex < units.length - 1) {
      size /= 1024;
      unitIndex++;
    }
    setFileSize(`Size: ${size.toFixed(2)} ${units[unitIndex]}`);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    const file = e.dataTransfer.files[0];
    handleFile(file);
  };

  const handleBrowseClick = (e) => {
    e.stopPropagation();
    fileInputRef.current.click();
  };

  const handleCancel = () => {
    setFileName('');
    setFileSize('');
    setError(false);
    fileInputRef.current.value = '';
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
          justifyContent: 'center',
        }}
      >
        <Typography variant="h4" align="center" gutterBottom>
          Upload Your Energy Data
        </Typography>
        <Typography variant="body1" align="center" color="text.secondary" gutterBottom>
          Upload your energy meter data files to get started. Our system will analyze your energy usage patterns and provide cost insights instantly.
        </Typography>

        <Paper
          elevation={3}
          onDrop={handleDrop}
          onDragOver={(e) => e.preventDefault()}
          onClick={handleBrowseClick}
          sx={{
            my: 4,
            p: 4,
            textAlign: 'center',
            border: '2px dashed #ccc',
            backgroundColor: '#fff',
            cursor: 'pointer',
          }}
        >
          <CloudUploadIcon sx={{ fontSize: 48, color: '#888' }} />
          <Typography variant="h6" sx={{ mt: 2 }}>
            Drag & Drop Your File Here
          </Typography>
          <Typography variant="body2" color="text.secondary">
            or <span style={{ color: '#ea922f', fontWeight: 500 }}>browse</span> to select a file
          </Typography>
          <input
            type="file"
            ref={fileInputRef}
            accept=".csv,.xlsx,.xls"
            onChange={(e) => handleFile(e.target.files[0])}
            style={{ display: 'none' }}
          />
        </Paper>

        {fileName && (
          <Box textAlign="center" mb={2}>
            <Typography variant="body1">{fileName}</Typography>
            <Typography variant="body2" color="text.secondary">{fileSize}</Typography>
          </Box>
        )}

        {error && (
          <Typography variant="body2" color="error" align="center" mb={2}>
            Invalid file format. Please upload a CSV or Excel file (.csv, .xlsx, .xls).
          </Typography>
        )}

        <Box textAlign="center" mb={2}>
          <Typography variant="subtitle1">Supported File Formats:</Typography>
          <Typography variant="body2">CSV (.csv), Excel (.xlsx), Excel Legacy (.xls)</Typography>
        </Box>

        <Stack direction="row" spacing={2} justifyContent="center">
          <Button
            variant="outlined"
            onClick={handleCancel}
            sx={{ color: '#ea922f', borderColor: '#ea922f', '&:hover': { borderColor: '#d47f22', backgroundColor: '#fff7f0' } }}
          >
            Cancel
          </Button>
          <Button
            variant="contained"
            sx={{ backgroundColor: '#ea922f', '&:hover': { backgroundColor: '#d47f22' } }}
            onClick={() => navigate('/process-data')}
            disabled={error || !fileName}
          >
            Next: Process Data
          </Button>
        </Stack>
      </Box>
      <Footer />
    </Box>
  );
}

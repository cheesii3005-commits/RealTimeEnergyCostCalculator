// frontend/src/pages/DataUpload.jsx
import React, { useRef, useState } from 'react';
import { Box, Button, Typography, Paper, Stack } from '@mui/material';
import CloudUploadIcon from '@mui/icons-material/CloudUpload';
import { useNavigate } from 'react-router-dom';
import Navbar from '../components/Navbar';
import Footer from '../components/Footer';
import { uploadMeterData } from '../utils/api';

export default function DataUpload() {
  const fileInputRef = useRef();
  const navigate = useNavigate();

  const [fileName, setFileName] = useState('');
  const [fileSize, setFileSize] = useState('');
  const [error, setError] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [fileObject, setFileObject] = useState(null);

  const validExtensions = ['.csv', '.xlsx', '.xls'];

  const handleFile = (file) => {
    setError(false);
    if (!file) return;

    const extension = '.' + file.name.split('.').pop().toLowerCase();
    if (!validExtensions.includes(extension)) {
      setError(true);
      setFileName('');
      setFileSize('');
      setFileObject(null);
      return;
    }

    setFileObject(file);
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
    setFileObject(null);
  };

  const handleNext = async () => {
    setError(false);
    // if no backend endpoint exists, instruct user to run the CLI loader
    if (!fileObject) {
      setError(true);
      return;
    }

    setUploading(true);
    try {
      const resp = await uploadMeterData(fileObject);
      // expected resp might include { success: true, customer_id: <id> } or similar
      const cid = resp.customer_id || resp.customerId || resp.customer || null;
      if (cid) {
        sessionStorage.setItem('uploadedCustomerId', String(cid));
      }
      // navigate to process data page - ProcessData will detect uploadedCustomerId
      navigate('/process-data');
    } catch (err) {
      console.warn('uploadMeterData failed, backend may not support /upload-meter endpoint', err);
      // Fallback: show instructions to run CLI loader (your existing script)
      // We navigate anyway; ProcessData / Invoice will explain how to use the CLI for meter injection.
      sessionStorage.removeItem('uploadedCustomerId');
      navigate('/process-data');
    } finally {
      setUploading(false);
    }
  };

  return (
    <Box display="flex" flexDirection="column" minHeight="100vh">
      <Navbar />
      <Box sx={{ backgroundColor: '#f4f4f4', flexGrow: 1, px: 2, py: 10, display: 'flex', flexDirection: 'column', justifyContent: 'center' }}>
        <Typography variant="h4" align="center" gutterBottom>Upload Your Energy Data</Typography>
        <Typography variant="body1" align="center" color="text.secondary" gutterBottom>Upload your energy meter data files to get started.</Typography>

        <Paper elevation={3} onDrop={handleDrop} onDragOver={(e) => e.preventDefault()} onClick={handleBrowseClick} sx={{ my:4, p:4, textAlign:'center', border:'2px dashed #ccc', backgroundColor:'#fff', cursor:'pointer' }}>
          <CloudUploadIcon sx={{ fontSize:48, color:'#888' }} />
          <Typography variant="h6" sx={{ mt:2 }}>Drag & Drop Your File Here</Typography>
          <Typography variant="body2" color="text.secondary">or <span style={{ color: '#ea922f', fontWeight:500 }}>browse</span> to select a file</Typography>
          <input type="file" ref={fileInputRef} accept=".csv,.xlsx,.xls" onChange={(e) => handleFile(e.target.files[0])} style={{ display: 'none' }} />
        </Paper>

        {fileName && (
          <Box textAlign="center" mb={2}>
            <Typography variant="body1">{fileName}</Typography>
            <Typography variant="body2" color="text.secondary">{fileSize}</Typography>
          </Box>
        )}

        {error && (
          <Typography variant="body2" color="error" align="center" mb={2}>Invalid file format or upload error. If backend does not support frontend uploads, use the CLI loader: <code>python3 current/src/data/load_sample_meter_data.py</code></Typography>
        )}

        <Stack direction="row" spacing={2} justifyContent="center">
          <Button variant="outlined" onClick={handleCancel} sx={{ color:'#ea922f', borderColor:'#ea922f' }}>Cancel</Button>
          <Button variant="contained" sx={{ backgroundColor:'#ea922f','&:hover':{backgroundColor:'#d47f22'} }} onClick={handleNext} disabled={error || !fileName || uploading}>
            {uploading ? 'Uploading...' : 'Next: Process Data'}
          </Button>
        </Stack>
      </Box>
      <Footer />
    </Box>
  );
}

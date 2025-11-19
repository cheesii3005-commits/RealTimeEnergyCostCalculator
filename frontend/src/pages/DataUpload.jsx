// frontend/src/pages/DataUpload.jsx
import React, { useRef, useState } from 'react';
import { Box, Button, Typography, Paper, Stack } from '@mui/material';
import CloudUploadIcon from '@mui/icons-material/CloudUpload';
import { useNavigate } from 'react-router-dom';
import Navbar from '../components/Navbar';
import Footer from '../components/Footer';
import { uploadMeterData, startDemo } from '../utils/api';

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

    if (!fileObject) {
      setError(true);
      return;
    }

    setUploading(true);
    try {
      // Prepare multipart form data correctly
      const form = new FormData();
      // 'file' is the common field name backend expects; change it if your API expects a different field.
      form.append('file', fileObject, fileObject.name);

      const fd = new FormData();
      fd.append('file', fileObject);               // key 'file' matches UploadFile parameter
      // optionally append customer_id if you have one:
      const existingId = sessionStorage.getItem('uploadedCustomerId');
      if (existingId) fd.append('customer_id', String(existingId));
      const resp = await uploadMeterData(fd);
      
      // if backend returned a customer id, store it
      if (resp && (resp.customer_id || resp.id)) {
        const cid = resp.customer_id || resp.id;
        sessionStorage.setItem('uploadedCustomerId', String(cid));
        navigate('/process-data');
        return;
      }

      // If backend returned no id but succeeded, create a fallback id
      const fallbackId = Math.floor(Math.random() * 90000) + 10000;
      sessionStorage.setItem('uploadedCustomerId', String(fallbackId));
      sessionStorage.setItem('uploadedFileName', fileObject.name || '');
      sessionStorage.setItem('uploadedFileSize', String(fileObject.size || 0));
      alert('Upload did not return an id — continuing in offline/dev mode with temporary id.');
      navigate('/process-data');
    } catch (err) {
      console.warn('uploadMeterData failed, backend may not support /upload-meter', err);
      // Dev fallback: allow flow to continue without backend
      const tempId = Math.floor(Math.random() * 90000) + 10000;
      sessionStorage.setItem('uploadedCustomerId', String(tempId));
      sessionStorage.setItem('uploadedFileName', fileObject.name || '');
      sessionStorage.setItem('uploadedFileSize', String(fileObject.size || 0));
      alert('Warning: backend upload failed — continuing in offline mode (temporary customer id created).');
      navigate('/process-data');
    } finally {
      setUploading(false);
    }
  };

  async function handleStartDemo() {
    try {
      const { customer_id } = await startDemo(); // ensures backend returns a demo customer id
      localStorage.setItem('demo_customer_id', String(customer_id));
      localStorage.setItem('demo_active', 'true');
      // fixed demo date range
      localStorage.setItem('demo_start', '2023-01-08T00:00:00+10:00');
      localStorage.setItem('demo_end', '2023-01-09T00:00:00+10:00');
      // ingestion NOT started yet — user must init ingestion explicitly later
      localStorage.setItem('demo_ingestion_started', 'false');
      navigate('/process-data');
    } catch (err) {
      console.error(err);
      alert('Failed to start demo: ' + (err.message || err));
    }
  }

  return (
    <Box display="flex" flexDirection="column" minHeight="100vh">
      <Navbar />
      <Box sx={{ backgroundColor: '#f4f4f4', flexGrow: 1, px: 2, py: 10, display: 'flex', flexDirection: 'column', justifyContent: 'center' }}>
        <Typography variant="h4" align="center" gutterBottom>Demo: Stream Sample Meter Data</Typography>
        <Typography variant="body1" align="center" color="text.secondary" gutterBottom>
          Start the demo mode to see streaming ingestion and live analytics.
        </Typography>

        <Paper elevation={3} sx={{ my:4, p:4, textAlign:'center', backgroundColor:'#fff' }}>
          <Typography variant="h6" sx={{ mb:2 }}>Use the demo dataset</Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb:2 }}>
            Demo will use a fixed date range and sample CSV. Ingestion will not start until you explicitly initialise it from the next page.
          </Typography>

          <Stack direction="row" spacing={2} justifyContent="center">
            <Button variant="contained" sx={{ backgroundColor:'#007bff' }} onClick={handleStartDemo}>
              Start Demo
            </Button>
            <Button variant="outlined" onClick={() => navigate('/process-data')}>
              Continue Without Demo
            </Button>
          </Stack>
        </Paper>

        <Box textAlign="center" mt={4}>
          <Typography variant="body2" color="text.secondary">
            Advanced: to re-run ingestion locally from CLI, use:
          </Typography>
          <Typography variant="caption" color="text.secondary" display="block" sx={{ mt:1 }}>
            python3 tools/demo_ingest/stream_ingest.py --csv "current/src/data/Sample Meter Data.cleaned.csv" --delay 5 --customer-id &lt;demo_customer_id&gt; --rebase-start "2023-01-08T00:00:00+10:00" --limit 288
          </Typography>
        </Box>
      </Box>
      <Footer />
    </Box>
  );
}

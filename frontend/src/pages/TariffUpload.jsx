import React, { useRef, useState } from 'react';
import { Box, Button, Typography, Paper, Stack, TextField, Alert, CircularProgress } from '@mui/material';
import CloudUploadIcon from '@mui/icons-material/CloudUpload';
import Navbar from '../components/Navbar';
import Footer from '../components/Footer';
import { useNavigate } from 'react-router-dom';
import { validateTariff, saveTariff } from '../utils/api';

export default function TariffManagementAdmin() {
  const fileInputRef = useRef(null);
  const navigate = useNavigate();
  const [fileName, setFileName] = useState('');
  const [fileSize, setFileSize] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [currentStep, setCurrentStep] = useState(0);
  const [tariffData, setTariffData] = useState(null);
  const [isValidating, setIsValidating] = useState(false);
  const [validationResult, setValidationResult] = useState(null);
  const [isSaving, setIsSaving] = useState(false);
  const [savedTariffId, setSavedTariffId] = useState(null);

  const handleFile = (file) => {
    setError('');
    setSuccess('');
    if (!file) return;

    if (!file.name.toLowerCase().endsWith('.json')) {
      setError('Invalid file format. Please upload a JSON file (.json).');
      setFileName('');
      setFileSize('');
      setTariffData(null);
      return;
    }

    const reader = new FileReader();
    reader.onload = (e) => {
      try {
        const json = JSON.parse(e.target.result);

        // basic structure checks (frontend-level)
        if (!json.provider || !json.tariff_code || !json.components || !Array.isArray(json.components)) {
          setError('Invalid tariff: missing top-level required fields (provider, tariff_code, components).');
          setSuccess('');
          setFileName('');
          setFileSize('');
          setTariffData(null);
          return;
        }

        setTariffData(json);
        setFileName(file.name);
        let size = file.size;
        const units = ['Bytes', 'KB', 'MB', 'GB'];
        let unitIndex = 0;
        while (size > 1024 && unitIndex < units.length - 1) {
          size /= 1024;
          unitIndex++;
        }
        setFileSize(`Size: ${size.toFixed(2)} ${units[unitIndex]}`);

        setSuccess('File parsed and basic structure looks good. Click Validate to run server validation.');
        setError('');
        setCurrentStep(1);
      } catch (err) {
        setError('File is not valid JSON.');
        setSuccess('');
        setFileName('');
        setFileSize('');
        setTariffData(null);
      }
    };
    reader.readAsText(file);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    handleFile(e.dataTransfer.files[0]);
  };

  const handleBrowseClick = () => {
    fileInputRef.current?.click();
  };

  const handleCancel = () => {
    setFileName('');
    setFileSize('');
    setError('');
    setSuccess('');
    setTariffData(null);
    setSavedTariffId(null);
    fileInputRef.current.value = '';
    setCurrentStep(0);
  };

  const validateTariffStructure = async () => {
    if (!tariffData) {
      setError('No tariff file loaded.');
      return;
    }
    setIsValidating(true);
    setError('');
    setSuccess('');
    try {
      const result = await validateTariff(tariffData);
      // result shape may vary — adapt:
      if (result.valid === false) {
        const errs = result.errors || result.message || JSON.stringify(result);
        setValidationResult(result);
        setError(`Validation failed: ${Array.isArray(errs) ? errs.join(', ') : errs}`);
        setIsValidating(false);
        return;
      }
      setValidationResult(result);
      setSuccess('Tariff validated by server.');
      setCurrentStep(2);
    } catch (err) {
      console.error('Validation error', err);
      const msg =
        (err.body && (err.body.errors || err.body.message)) ||
        err.message ||
        'Unknown validation error';
      setError(String(msg));
    } finally {
      setIsValidating(false);
    }
  };

  const handleSaveTariff = async () => {
    if (!tariffData) {
      setError('No tariff loaded to save.');
      return;
    }
    setIsSaving(true);
    setError('');
    setSuccess('');
    try {
      const result = await saveTariff(tariffData);
      // backend returns tariff_version_id (per demo)
      const tvId = result.tariff_version_id || result.id || result.tariffId;
      if (!tvId) {
        setError(`Unexpected server response when saving tariff: ${JSON.stringify(result)}`);
        return;
      }
      setSavedTariffId(tvId);
      localStorage.setItem('lastSavedTariffVersion', String(tvId));
      setSuccess(`Tariff saved (version id: ${tvId}).`);
      setCurrentStep(3);
    } catch (err) {
      console.error('Save tariff error', err);
      const msg =
        (err.body && (err.body.message || JSON.stringify(err.body))) ||
        err.message ||
        'Unknown save error';
      setError(String(msg));
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <Box display="flex" flexDirection="column" minHeight="100vh">
      <Navbar />
      <Box sx={{
        backgroundColor: '#f4f4f4',
        flexGrow: 1,
        px: 2,
        py: 10,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
      }}>
        <Typography variant="h4" align="center" gutterBottom>Tariff Management Admin</Typography>
        <Typography variant="body1" align="center" color="text.secondary" gutterBottom>
          Upload canonical JSON tariff files, validate them, and run energy cost calculations.
        </Typography>

        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2} sx={{ mb: 4 }}>
          {['Upload Tariff', 'Validate Tariff', 'Save Tariff', 'Calculate Invoice'].map((label, index) => (
            <Box key={index} sx={{
              px: 2, py: 1, borderRadius: 2,
              backgroundColor: index <= currentStep ? '#ea922f' : '#e0e0e0',
              color: index <= currentStep ? '#fff' : '#666',
              fontWeight: index === currentStep ? 600 : 400,
              textAlign: 'center', cursor: 'pointer'
            }} onClick={() => setCurrentStep(index)}>
              {label}
            </Box>
          ))}
        </Stack>

        {currentStep === 0 && (
          <Paper elevation={3} onDrop={handleDrop} onDragOver={(e) => e.preventDefault()} sx={{ p:4, textAlign:'center', border:'2px dashed #ccc', backgroundColor:'#fff', width:'100%', maxWidth:600 }}>
            <CloudUploadIcon sx={{ fontSize:48, color:'#888' }} />
            <Typography variant="h6" sx={{ mt: 2 }}>Drag & Drop Your JSON File Here</Typography>
            <Typography variant="body2" color="text.secondary" gutterBottom>or click the button below to browse</Typography>

            <Button variant="contained" sx={{ backgroundColor:'#ea922f', mt: 2, '&:hover':{ backgroundColor:'#d47f22'} }} onClick={handleBrowseClick}>Browse Files</Button>
            <input type="file" ref={fileInputRef} accept=".json" onChange={(e)=>handleFile(e.target.files[0])} style={{display:'none'}}/>

            {fileName && (<Box mt={2}><Typography>{fileName}</Typography><Typography variant="body2" color="text.secondary">{fileSize}</Typography></Box>)}
            {error && <Alert severity="error" sx={{ mt:2 }}>{error}</Alert>}
            {success && <Alert severity="success" sx={{ mt:2 }}>{success}</Alert>}
            <Box mt={2}><Typography variant="body2">Supported Format: JSON (.json)</Typography></Box>
          </Paper>
        )}

        {currentStep === 1 && (
          <Paper elevation={3} sx={{ p:4, width:'100%', maxWidth:600 }}>
            <Typography variant="h6" gutterBottom>Validate Tariff Structure</Typography>
            <Typography variant="body2" color="text.secondary" sx={{ mb:2 }}>File: <strong>{fileName}</strong></Typography>
            {error && <Alert severity="error" sx={{ mb:2 }}>{error}</Alert>}
            {success && <Alert severity="success" sx={{ mb:2 }}>{success}</Alert>}
            <Stack direction="row" spacing={2} justifyContent="center">
              <Button variant="outlined" onClick={() => setCurrentStep(0)} sx={{ color:'#ea922f', borderColor:'#ea922f' }} disabled={isValidating}>Back</Button>
              <Button variant="contained" sx={{ backgroundColor:'#ea922f','&:hover':{backgroundColor:'#d47f22'}}} onClick={validateTariffStructure} disabled={isValidating}>
                {isValidating ? <><CircularProgress size={18} color="inherit" sx={{ mr:1 }}/> Validating...</> : 'Validate Tariff'}
              </Button>
            </Stack>
          </Paper>
        )}

        {currentStep === 2 && (
          <Paper elevation={3} sx={{ p:4, width:'100%', maxWidth:600 }}>
            <Typography variant="h6" gutterBottom>Save Validated Tariff</Typography>
            {error && <Alert severity="error" sx={{ mb:2 }}>{error}</Alert>}
            {success && <Alert severity="success" sx={{ mb:2 }}>{success}</Alert>}
            <Stack direction="row" spacing={2} justifyContent="center">
              <Button variant="outlined" onClick={() => setCurrentStep(1)} sx={{ color:'#ea922f', borderColor:'#ea922f' }} disabled={isSaving}>Back</Button>
              <Button variant="contained" sx={{ backgroundColor:'#ea922f','&:hover':{backgroundColor:'#d47f22'}}} onClick={handleSaveTariff} disabled={isSaving}>
                {isSaving ? <><CircularProgress size={18} color="inherit" sx={{ mr:1 }}/> Saving...</> : 'Save Tariff'}
              </Button>
            </Stack>
          </Paper>
        )}

        {currentStep === 3 && (
          <Paper elevation={3} sx={{ p:4, width:'100%', maxWidth:600 }}>
            <Typography variant="h6" gutterBottom>Tariff Saved Successfully!</Typography>
            <Alert severity="success" sx={{ mb:2 }}>Tariff saved successfully! Now you can run calculations for customers.</Alert>

            {savedTariffId && (
              <Box sx={{ p:2, backgroundColor:'#f5f5f5', borderRadius:2, mb:2, border:'2px solid #ea922f' }}>
                <Typography variant="h6" color="primary" gutterBottom>Your Tariff ID</Typography>
                <Typography variant="h4" sx={{ fontFamily:'monospace', fontWeight:'bold', color:'#ea922f', textAlign:'center' }}>{savedTariffId}</Typography>
                <Typography variant="body2" color="text.secondary" sx={{ mt:1, textAlign:'center' }}>Use this ID when calculating invoices for customers</Typography>
              </Box>
            )}

            <Stack direction="row" spacing={2} justifyContent="center">
              <Button variant="outlined" onClick={() => setCurrentStep(2)} sx={{ color:'#ea922f', borderColor:'#ea922f' }}>Back</Button>
              <Button variant="contained" sx={{ backgroundColor:'#ea922f','&:hover':{backgroundColor:'#d47f22'}}} onClick={() => navigate('/invoice')}>Calculate Invoice</Button>
            </Stack>
          </Paper>
        )}

        <Box mt={2}><Button onClick={handleCancel} sx={{ color:'#ea922f' }}>Start Over</Button></Box>
      </Box>
      <Footer />
    </Box>
  );
}
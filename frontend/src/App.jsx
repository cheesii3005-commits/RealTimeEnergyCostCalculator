import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';

import Home from './pages/home';
import DataUpload from './pages/DataUpload';
import ProcessData from './pages/ProcessData';
import Analysis from './pages/Analysis';
import TariffUpload from './pages/TariffUpload';
import Invoice from './pages/Invoice';

function App() {
  return (
    <Router>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/DataUpload" element={<DataUpload />} />
        <Route path="/ProcessData" element={<ProcessData />} />
        <Route path="/Analysis" element={<Analysis />} />
        <Route path="/TariffUpload" element={<TariffUpload />} />
        <Route path="/invoice" element={<Invoice/>} />
      </Routes>
    </Router>
  );
}

export default App;


import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';

import Home from './pages/home';
import DataUpload from './pages/DataUpload';
import ProcessData from './pages/ProcessData';
import Analysis from './pages/Analysis';

function App() {
  return (
    <Router>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/DataUpload" element={<DataUpload />} />
        <Route path="/ProcessData" element={<ProcessData />} />
        <Route path="/Analysis" element={<Analysis />} />
      </Routes>
    </Router>
  );
}

export default App;

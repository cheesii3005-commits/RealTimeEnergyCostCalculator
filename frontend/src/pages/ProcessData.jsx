import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';

export default function ProcessData() {
  const navigate = useNavigate();
  const [step, setStep] = useState(1);

  // Inputs
  const [provider, setProvider] = useState('');
  const [customProvider, setCustomProvider] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [userName, setUserName] = useState('');

  // State for "Other" provider selection
  const [isOtherSelected, setIsOtherSelected] = useState(false);
  const [loading, setLoading] = useState(false);
  const [results, setResults] = useState(null);

  // Format date for input fields
  const formatDateForInput = (date) => {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, '0');
    const day = String(date.getDate()).padStart(2, '0');
    return `${year}-${month}-${day}`;
  };

  // Initialize dates to one month ago and today
  useEffect(() => {
    const today = new Date();
    const oneMonthAgo = new Date();
    oneMonthAgo.setMonth(today.getMonth() - 1);
    setStartDate(formatDateForInput(oneMonthAgo));
    setEndDate(formatDateForInput(today));
  }, []);

  const goToStep = (n) => {
    setStep(n);
    setLoading(false);
  };

  const handleCalculate = () => {
    setLoading(true);
    setTimeout(() => {
      const sDate = new Date(startDate);
      const eDate = new Date(endDate);
      const daysDiff = Math.floor((eDate - sDate) / (1000 * 60 * 60 * 24)) + 1;
      const usage = Math.round(daysDiff * 10.8);
      const unitPrice = 0.28;
      const charges = usage * unitPrice;
      const lossFactor = 1.06;
      const totalExGST = charges * lossFactor;
      const total = totalExGST * 1.1;

      setResults({
        usage,
        unitPrice,
        charges,
        lossFactor,
        totalExGST,
        total,
        providerDisplay: provider === 'Other' ? customProvider : provider,
        formattedPeriod: `${sDate.toLocaleDateString()} - ${eDate.toLocaleDateString()}`
      });

      goToStep(5);
    }, 1500);
  };

  return (
    <div>
      <header className="header">
        <div className="logo">
          <img src={logo} alt="Logo" />
          <div className="logo-text">
            <span className="logo-title">Real-Time Energy Cost</span>
            <span className="logo-subtitle">Analytics System</span>
          </div>
        </div>
        <nav className="nav">
          <a href="/">Home</a>
          <a href="#">Help</a>
          <a href="#">Support</a>
          <button className="btn btn-primary">Start Now</button>
        </nav>
      </header>

      <main className="container">
        <div className="steps">
          {['Upload Data', 'Process Data', 'View Analysis'].map((label, i) => (
            <React.Fragment key={i}>
              <div className={`step ${step === i + 1 ? 'active' : ''}`}>
                <div className="step-number">{i + 1}</div>
                <div className="step-label">{label}</div>
              </div>
              {i < 2 && <div className="step-connector" />}
            </React.Fragment>
          ))}
        </div>

        <h1 className="page-title">Instant Cost Calculations</h1>

        <div className="card conversation-container">
          {/* Step 1: Provider */}
          {step === 1 && (
            <div className="form-step active">
              <div className="message-bubble">Who's your provider?</div>
              <div className="provider-list">
                {['Origin Energy', 'AGL', 'Energy Australia', 'Other'].map((p) => (
                  <div key={p} className={`provider-option ${provider === p ? 'selected' : ''}`} onClick={() => {
                    setProvider(p);
                    setIsOtherSelected(p === 'Other');
                  }}>
                    <div className="provider-logo">{p === 'Other' ? '+' : '⚡'}</div>
                    <div className="provider-name">{p}</div>
                  </div>
                ))}
              </div>
              {isOtherSelected && (
                <input className="input-field" placeholder="Enter provider" value={customProvider} onChange={(e) => setCustomProvider(e.target.value)} />
              )}
              <div className="button-group">
                <button className="btn btn-primary" onClick={() => goToStep(2)} disabled={!provider || (provider === 'Other' && customProvider.trim() === '')}>Next</button>
              </div>
            </div>
          )}

          {/* Step 2: Start Date */}
          {step === 2 && (
            <div className="form-step active">
              <div className="message-bubble">From which date should we start?</div>
              <input type="date" className="input-field" value={startDate} max={endDate} onChange={(e) => setStartDate(e.target.value)} />
              <div className="button-group">
                <button className="btn btn-outline" onClick={() => goToStep(1)}>Back</button>
                <button className="btn btn-primary" onClick={() => goToStep(3)} disabled={!startDate}>Next</button>
              </div>
            </div>
          )}

          {/* Step 3: End Date */}
          {step === 3 && (
            <div className="form-step active">
              <div className="message-bubble">What's the end date?</div>
              <input type="date" className="input-field" value={endDate} min={startDate} onChange={(e) => setEndDate(e.target.value)} />
              <div className="button-group">
                <button className="btn btn-outline" onClick={() => goToStep(2)}>Back</button>
                <button className="btn btn-primary" onClick={() => goToStep(4)} disabled={!endDate}>Next</button>
              </div>
            </div>
          )}

          {/* Step 4: Name */}
          {step === 4 && (
            <div className="form-step active">
              <div className="message-bubble">What's your name?</div>
              <input className="input-field" placeholder="Enter your name" value={userName} onChange={(e) => setUserName(e.target.value)} />
              <div className="button-group">
                <button className="btn btn-outline" onClick={() => goToStep(3)}>Back</button>
                <button className="btn btn-primary" onClick={handleCalculate} disabled={!userName}>Calculate</button>
              </div>
            </div>
          )}

          {/* Step 5: Loading */}
          {loading && (
            <div className="form-step active">
              <div className="loading">
                <div className="loading-spinner"></div>
                <p>Crunching your numbers...</p>
              </div>
            </div>
          )}

          {/* Step 6: Results */}
          {step === 5 && results && (
            <div className="form-step active">
              <div className="message-bubble">All done! Here's what we found for you, <strong>{userName}</strong> 👇</div>
              <div className="result-card">
                <div className="result-title">Energy Cost Summary</div>
                <div className="result-item"><span>Provider:</span> {results.providerDisplay}</div>
                <div className="result-item"><span>Period:</span> {results.formattedPeriod}</div>
                <div className="result-item"><span>Total Usage:</span> {results.usage} kWh</div>
                <div className="result-item"><span>Unit Price:</span> ${results.unitPrice.toFixed(2)}/kWh</div>
                <div className="result-item"><span>Charges:</span> ${results.charges.toFixed(2)}</div>
                <div className="result-item"><span>Loss Factor:</span> {results.lossFactor.toFixed(2)}</div>
                <div className="result-item"><span>Total (Ex. GST):</span> ${results.totalExGST.toFixed(2)}</div>
                <div className="result-item"><span>Total for {userName}:</span> ${results.total.toFixed(2)}</div>
              </div>
              <div className="button-group">
                <button className="btn btn-outline" onClick={() => goToStep(1)}>Recalculate</button>
               <button className="btn btn-primary" onClick={() => navigate('/analysis')}>Next: View Full Analysis</button>
              </div>
            </div>
          )}
        </div>
      </main>

      <footer>© Real-Time Energy Cost Analytics System 2025</footer>
    </div>
  );
}

import React, { useState, useEffect } from 'react';
import './App.css';
import ForecastPage from './components/ForecastPage';
import DispatchPage from './components/DispatchPage';
import BidBandsPage from './components/BidBandsPage';

const TABS = [
  { id: 'forecast', label: 'Price Forecast', Page: ForecastPage },
  { id: 'dispatch', label: 'Dispatch', Page: DispatchPage },
  { id: 'bidbands', label: 'Bid Bands', Page: BidBandsPage },
];

function App() {
  const [darkMode, setDarkMode] = useState(true);
  const [activeTab, setActiveTab] = useState('forecast');

  useEffect(() => {
    document.body.className = darkMode ? 'dark' : 'light';
  }, [darkMode]);

  const toggleDarkMode = () => {
    setDarkMode(!darkMode);
  };

  return (
    <div className={`app ${darkMode ? 'dark' : 'light'}`}>
      <header className="header">
        <div className="brand">
          <span className="pulse-dot" aria-hidden="true"></span>
          <h1 className="title">NEM Forward</h1>
        </div>

        <nav className="main-tabs">
          {TABS.map(({ id, label }) => (
            <button
              key={id}
              className={`tab-button ${activeTab === id ? 'active' : ''}`}
              onClick={() => setActiveTab(id)}
            >
              {label}
            </button>
          ))}
        </nav>

        <div className="dark-mode-toggle">
          <span className="toggle-label">Dark</span>
          <div
            className={`toggle-switch ${darkMode ? 'active' : ''}`}
            onClick={toggleDarkMode}
          >
            <div className="toggle-slider"></div>
          </div>
        </div>
      </header>

      <div className="content">
        {TABS.map(({ id, Page }) =>
          activeTab === id ? <Page key={id} darkMode={darkMode} /> : null
        )}
      </div>
    </div>
  );
}

export default App;

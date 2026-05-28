import { useState, useEffect } from 'react'
import MarketCard from './components/MarketCard'
import LivePricesPanel from './components/LivePricesPanel'
import CompletePortfolioPanel from './components/CompletePortfolioPanel'
import AIScannerPanel from './components/AIScannerPanel'
import HistoricalPanel from './components/HistoricalPanel'
import ZerodhaDashboardPanel from './components/ZerodhaDashboardPanel'
import DecisionLogPanel from './components/DecisionLogPanel'

const API_BASE = "http://localhost:8000/api";

function App() {
  const [marketData, setMarketData] = useState(null);
  const [activeTab, setActiveTab] = useState('scanner'); // scanner, historical, portfolio, zerodha

  useEffect(() => {
    const fetchData = async () => {
      try {
        const marketRes = await fetch(`${API_BASE}/market-regime`);
        const marketJson = await marketRes.json();
        setMarketData(marketJson);
      } catch (error) {
        console.error("Failed to fetch data", error);
      }
    }
    fetchData();
  }, []);

  const tabs = [
    { id: 'scanner', label: '🤖 AI Scanner', icon: '🤖' },
    { id: 'decisions', label: '🧠 Argus Brain', icon: '🧠' },
    { id: 'historical', label: '📜 Historical', icon: '📜' },
    { id: 'portfolio', label: '💼 Portfolio', icon: '💼' },
    { id: 'zerodha', label: '🪁 Zerodha', icon: '🪁' },
  ];

  return (
    <div className="min-h-screen bg-slate-900 text-gray-100 p-8 font-sans">
      <header className="mb-8 border-b border-gray-700 pb-4">
        <div className="flex justify-between items-center mb-4">
          <div>
            <h1 className="text-3xl font-bold bg-clip-text text-transparent bg-gradient-to-r from-blue-400 to-teal-400">
              AI Trading Agent <span className="text-xs bg-purple-800 text-purple-200 px-2 py-1 rounded ml-2">v6.0 ML</span>
            </h1>
            <p className="text-gray-400 mt-1">Indian Markets • 400 Stocks • ML-Powered Training</p>
          </div>
          <div className="flex items-center gap-4">
            <div className="text-right">
              <p className="text-sm text-gray-400">System Status</p>
              <p className="text-green-400 font-semibold flex items-center gap-2">
                <span className="w-2 h-2 rounded-full bg-green-500 animate-pulse"></span>
                Engine Online
              </p>
            </div>
          </div>
        </div>

        {/* Tab Navigation */}
        <div className="flex gap-2">
          {tabs.map(tab => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`px-5 py-2.5 rounded-lg font-medium transition-all ${activeTab === tab.id
                ? 'bg-gradient-to-r from-blue-600 to-purple-600 text-white shadow-lg'
                : 'bg-slate-800 text-gray-400 hover:bg-slate-700 hover:text-gray-200'
                }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </header>

      {/* Scanner Tab - stays mounted, hidden when not active */}
      <div className={activeTab === 'scanner' ? '' : 'hidden'}>
        {/* 🤖 Advanced AI Scanner - Primary Feature */}
        <section className="mb-8">
          <AIScannerPanel />
        </section>

        {/* Market Overview */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-8">
          <MarketCard data={marketData} />
          <div className="md:col-span-2">
            <LivePricesPanel />
          </div>
        </div>

        {/* Complete Portfolio - Equities, MF, US Stocks */}
        {/* Removed from here, moved to dedicated tab */}
      </div>

      {/* Decision Log Tab - stays mounted, hidden when not active */}
      <div className={activeTab === 'decisions' ? '' : 'hidden'}>
        <section className="mb-8">
          <DecisionLogPanel />
        </section>
      </div>

      {/* Historical Tab - stays mounted, hidden when not active */}
      <div className={activeTab === 'historical' ? '' : 'hidden'}>
        <section className="mb-8">
          <HistoricalPanel />
        </section>
      </div>

      {/* Portfolio Tab - stays mounted, hidden when not active */}
      <div className={activeTab === 'portfolio' ? '' : 'hidden'}>
        <section className="mb-8">
          <CompletePortfolioPanel />
        </section>
      </div>

      {/* Zerodha Tab - stays mounted, hidden when not active */}
      <div className={activeTab === 'zerodha' ? '' : 'hidden'}>
        <section className="mb-8">
          <ZerodhaDashboardPanel />
        </section>
      </div>

      <footer className="mt-12 text-center text-gray-500 text-sm">
        &copy; 2026 AI Trading Systems. ML-Powered Analysis. SEBI Compliant.
      </footer>
    </div>
  )
}

export default App;



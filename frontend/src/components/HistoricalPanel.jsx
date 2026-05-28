import React, { useState, useEffect } from 'react';

const API_BASE = "http://localhost:8000/api";

export default function HistoricalPanel() {
    const [loading, setLoading] = useState(false);
    const [predictions, setPredictions] = useState([]);
    const [stats, setStats] = useState(null);
    const [filter, setFilter] = useState('all'); // all, pending, win, loss
    const [selectedPrediction, setSelectedPrediction] = useState(null);
    const [investmentAmount, setInvestmentAmount] = useState('');
    const [buyingPrice, setBuyingPrice] = useState('');
    const [showModal, setShowModal] = useState(false);

    const fetchData = async () => {
        setLoading(true);
        try {
            const [predRes, statsRes] = await Promise.all([
                fetch(`${API_BASE}/training/predictions/deduplicated`),
                fetch(`${API_BASE}/training/stats`)
            ]);

            const predData = await predRes.json();
            const statsData = await statsRes.json();

            setPredictions(predData.predictions || []);
            setStats(statsData);
        } catch (err) {
            console.error("Failed to fetch historical data", err);
        }
        setLoading(false);
    };

    useEffect(() => {
        fetchData();
    }, []);

    const formatDate = (iso) => {
        if (!iso) return '-';
        const d = new Date(iso);
        return d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: '2-digit' });
    };

    const formatPrice = (price) => {
        if (!price) return '-';
        return new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(price);
    };

    const getStatusBadge = (status) => {
        const badges = {
            pending: 'bg-yellow-600 text-yellow-100',
            win: 'bg-green-600 text-green-100',
            loss: 'bg-red-600 text-red-100',
            expired: 'bg-gray-600 text-gray-100'
        };
        return badges[status] || 'bg-gray-600';
    };

    const filteredPredictions = predictions.filter(p => {
        if (filter === 'all') return true;
        return p.status === filter;
    }).reverse();

    // Calculate P&L for a prediction
    const calculatePnL = (pred) => {
        if (!pred.invested_amount) return null;
        const invested = pred.invested_amount;
        const buyPrice = pred.buying_price || pred.entry_price;
        const currentPrice = pred.outcome_price || pred.entry_price;

        const shares = invested / buyPrice;
        const currentValue = shares * currentPrice;
        const pnl = currentValue - invested;
        const pnlPct = ((currentPrice - buyPrice) / buyPrice) * 100;

        return {
            invested,
            buyPrice,
            shares: shares.toFixed(2),
            currentValue: currentValue.toFixed(0),
            pnl: pnl.toFixed(0),
            pnlPct: pnlPct.toFixed(1)
        };
    };

    // Open investment modal
    const openInvestmentModal = (pred) => {
        setSelectedPrediction(pred);
        setInvestmentAmount(pred.invested_amount || '');
        setBuyingPrice(pred.buying_price || pred.entry_price || '');
        setShowModal(true);
    };

    // Save investment
    const saveInvestment = async () => {
        if (!selectedPrediction || !investmentAmount) return;

        try {
            const response = await fetch(`${API_BASE}/training/investment`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    prediction_id: selectedPrediction.id,
                    amount: parseFloat(investmentAmount),
                    buying_price: parseFloat(buyingPrice) || selectedPrediction.entry_price
                })
            });

            if (response.ok) {
                // Update local state
                setPredictions(prev => prev.map(p =>
                    p.id === selectedPrediction.id
                        ? { ...p, invested_amount: parseFloat(investmentAmount), buying_price: parseFloat(buyingPrice) }
                        : p
                ));
                setShowModal(false);
                fetchData(); // Refresh data
            }
        } catch (err) {
            console.error("Failed to save investment", err);
        }
    };

    // Calculate total portfolio stats
    const portfolioStats = predictions.reduce((acc, pred) => {
        if (pred.invested_amount) {
            acc.totalInvested += pred.invested_amount;
            const pnl = calculatePnL(pred);
            if (pnl) {
                acc.totalPnL += parseFloat(pnl.pnl);
            }
        }
        return acc;
    }, { totalInvested: 0, totalPnL: 0 });

    return (
        <div className="bg-gradient-to-br from-slate-900 to-gray-900 border border-slate-700 rounded-xl p-6">
            {/* Header */}
            <div className="flex justify-between items-center mb-6">
                <div>
                    <h2 className="text-2xl font-bold text-gray-100 flex items-center gap-3">
                        📜 Historical Predictions
                    </h2>
                    <p className="text-gray-400 text-sm mt-1">
                        ML Training Data • Click row to add investment
                    </p>
                </div>
                <button
                    onClick={fetchData}
                    disabled={loading}
                    className="bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-lg text-sm disabled:opacity-50"
                >
                    {loading ? '⟳ Loading...' : '🔄 Refresh'}
                </button>
            </div>

            {/* Stats Summary */}
            {stats && (
                <div className="grid grid-cols-6 gap-4 mb-6">
                    <div className="bg-slate-800/50 rounded-lg p-4 text-center">
                        <p className="text-xs text-gray-400">Total Signals</p>
                        <p className="text-2xl font-bold text-gray-200">{stats.total_predictions}</p>
                    </div>
                    <div className="bg-slate-800/50 rounded-lg p-4 text-center">
                        <p className="text-xs text-gray-400">Wins</p>
                        <p className="text-2xl font-bold text-green-400">{stats.wins}</p>
                    </div>
                    <div className="bg-slate-800/50 rounded-lg p-4 text-center">
                        <p className="text-xs text-gray-400">Losses</p>
                        <p className="text-2xl font-bold text-red-400">{stats.losses}</p>
                    </div>
                    <div className="bg-slate-800/50 rounded-lg p-4 text-center">
                        <p className="text-xs text-gray-400">Win Rate</p>
                        <p className={`text-2xl font-bold ${stats.win_rate >= 50 ? 'text-green-400' : 'text-red-400'}`}>
                            {stats.win_rate}%
                        </p>
                    </div>
                    <div className="bg-slate-800/50 rounded-lg p-4 text-center border border-blue-500/30">
                        <p className="text-xs text-gray-400">💰 Invested</p>
                        <p className="text-xl font-bold text-blue-400">{formatPrice(portfolioStats.totalInvested)}</p>
                    </div>
                    <div className={`bg-slate-800/50 rounded-lg p-4 text-center border ${portfolioStats.totalPnL >= 0 ? 'border-green-500/30' : 'border-red-500/30'}`}>
                        <p className="text-xs text-gray-400">📈 P&L</p>
                        <p className={`text-xl font-bold ${portfolioStats.totalPnL >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                            {portfolioStats.totalPnL >= 0 ? '+' : ''}{formatPrice(portfolioStats.totalPnL)}
                        </p>
                    </div>
                </div>
            )}

            {/* Filters */}
            <div className="flex gap-2 mb-4">
                {['all', 'pending', 'win', 'loss'].map(f => (
                    <button
                        key={f}
                        onClick={() => setFilter(f)}
                        className={`px-3 py-1.5 rounded-lg text-xs font-medium capitalize ${filter === f
                            ? 'bg-blue-600 text-white'
                            : 'bg-slate-800 text-gray-400 hover:bg-slate-700'
                            }`}
                    >
                        {f === 'all' ? '📊 All' : f === 'pending' ? '⏳ Pending' : f === 'win' ? '✅ Wins' : '❌ Losses'}
                    </button>
                ))}
            </div>

            {/* Predictions Table */}
            {filteredPredictions.length > 0 ? (
                <div className="overflow-x-auto max-h-[500px] overflow-y-auto border border-slate-700 rounded-lg">
                    <table className="w-full text-sm">
                        <thead className="sticky top-0 bg-slate-900">
                            <tr className="border-b border-gray-700 text-gray-400 text-xs">
                                <th className="py-2 text-left">Date</th>
                                <th className="py-2 text-left">Stock</th>
                                <th className="py-2 text-left">Timeframe</th>
                                <th className="py-2 text-right">Entry</th>
                                <th className="py-2 text-right">Target</th>
                                <th className="py-2 text-center">📊 Perf</th>
                                <th className="py-2 text-center">Status</th>
                                <th className="py-2 text-right">💰 Invested</th>
                                <th className="py-2 text-right">📈 P&L</th>
                                <th className="py-2 text-center">Action</th>
                            </tr>
                        </thead>
                        <tbody>
                            {filteredPredictions.map((pred, i) => {
                                const pnl = calculatePnL(pred);
                                // Get latest hourly tracking performance
                                const latestTracking = pred.hourly_tracking && pred.hourly_tracking.length > 0
                                    ? pred.hourly_tracking[pred.hourly_tracking.length - 1]
                                    : null;
                                const perfReturn = latestTracking?.return_pct || pred.return_pct || 0;
                                return (
                                    <tr
                                        key={pred.id || i}
                                        className="border-b border-gray-800 hover:bg-slate-800/50 cursor-pointer transition-colors"
                                        onClick={() => openInvestmentModal(pred)}
                                    >
                                        <td className="py-3 text-gray-400 text-xs">
                                            {formatDate(pred.created_at)}
                                        </td>
                                        <td className="py-3">
                                            <span className="font-mono font-bold text-blue-400">
                                                {pred.ticker?.replace('.NS', '')}
                                            </span>
                                        </td>
                                        <td className="py-3">
                                            <span className="text-xs bg-slate-700 px-2 py-1 rounded">
                                                {pred.timeframe?.replace('_', ' ')}
                                            </span>
                                        </td>
                                        <td className="py-3 text-right font-mono">
                                            {formatPrice(pred.entry_price)}
                                        </td>
                                        <td className="py-3 text-right font-mono text-green-400">
                                            {formatPrice(pred.target_price)}
                                        </td>
                                        <td className="py-3 text-center">
                                            <span className={`text-xs font-bold px-2 py-1 rounded ${perfReturn > 2 ? 'bg-green-900/50 text-green-400' :
                                                    perfReturn > 0 ? 'bg-green-900/30 text-green-300' :
                                                        perfReturn < -2 ? 'bg-red-900/50 text-red-400' :
                                                            perfReturn < 0 ? 'bg-red-900/30 text-red-300' :
                                                                'bg-gray-700 text-gray-400'
                                                }`}>
                                                {perfReturn > 0 ? '+' : ''}{perfReturn.toFixed(1)}%
                                            </span>
                                        </td>
                                        <td className="py-3 text-center">
                                            <span className={`text-xs px-2 py-1 rounded capitalize ${getStatusBadge(pred.status)}`}>
                                                {pred.status}
                                            </span>
                                        </td>
                                        <td className="py-3 text-right font-mono text-blue-400">
                                            {pred.invested_amount ? formatPrice(pred.invested_amount) : '-'}
                                        </td>
                                        <td className={`py-3 text-right font-bold ${pnl && pnl.pnl >= 0 ? 'text-green-400' : pnl && pnl.pnl < 0 ? 'text-red-400' : 'text-gray-400'}`}>
                                            {pnl ? `${pnl.pnl >= 0 ? '+' : ''}${formatPrice(pnl.pnl)}` : '-'}
                                        </td>
                                        <td className="py-3 text-center">
                                            <button
                                                onClick={(e) => { e.stopPropagation(); openInvestmentModal(pred); }}
                                                className="bg-purple-600 hover:bg-purple-700 text-white px-3 py-1 rounded text-xs"
                                            >
                                                {pred.invested_amount ? '✏️ Edit' : '💰 Add'}
                                            </button>
                                        </td>
                                    </tr>
                                );
                            })}
                        </tbody>
                    </table>
                </div>
            ) : (
                <div className="text-center py-12 text-gray-400">
                    <p className="text-4xl mb-3">📜</p>
                    <p className="text-lg">No predictions recorded yet</p>
                    <p className="text-sm mt-2">Run a scan to record predictions for ML training</p>
                </div>
            )}

            {/* Training Info */}
            <div className="mt-6 bg-slate-800/30 rounded-lg p-4 text-sm text-gray-400">
                <p className="flex items-center gap-2">
                    <span>🧠</span>
                    <span>Predictions are validated hourly during market hours (9:15 AM - 3:30 PM IST).
                        Click on any row to add your investment amount.</span>
                </p>
            </div>

            {/* Investment Modal */}
            {showModal && selectedPrediction && (
                <div className="fixed inset-0 bg-black/70 flex items-center justify-center z-50" onClick={() => setShowModal(false)}>
                    <div className="bg-slate-900 border border-slate-600 rounded-xl p-6 w-full max-w-md shadow-2xl" onClick={(e) => e.stopPropagation()}>
                        <div className="flex justify-between items-center mb-6">
                            <h3 className="text-xl font-bold text-white">💰 Track Investment</h3>
                            <button onClick={() => setShowModal(false)} className="text-gray-400 hover:text-white text-2xl">&times;</button>
                        </div>

                        {/* Stock Info */}
                        <div className="bg-slate-800 rounded-lg p-4 mb-4">
                            <div className="flex justify-between items-center mb-2">
                                <span className="font-mono font-bold text-blue-400 text-lg">
                                    {selectedPrediction.ticker?.replace('.NS', '')}
                                </span>
                                <span className={`text-xs px-2 py-1 rounded ${getStatusBadge(selectedPrediction.status)}`}>
                                    {selectedPrediction.status}
                                </span>
                            </div>
                            <div className="grid grid-cols-3 gap-4 text-sm">
                                <div>
                                    <p className="text-gray-400 text-xs">Entry</p>
                                    <p className="font-mono text-white">{formatPrice(selectedPrediction.entry_price)}</p>
                                </div>
                                <div>
                                    <p className="text-gray-400 text-xs">Target</p>
                                    <p className="font-mono text-green-400">{formatPrice(selectedPrediction.target_price)}</p>
                                </div>
                                <div>
                                    <p className="text-gray-400 text-xs">Stop Loss</p>
                                    <p className="font-mono text-red-400">{formatPrice(selectedPrediction.stop_loss)}</p>
                                </div>
                            </div>
                            <div className="mt-2 text-xs text-gray-400">
                                Timeframe: {selectedPrediction.timeframe?.replace('_', ' ')} |
                                Expected Return: ~{((selectedPrediction.target_price - selectedPrediction.entry_price) / selectedPrediction.entry_price * 100).toFixed(0)}%
                            </div>
                        </div>

                        {/* Investment Input */}
                        <div className="mb-4">
                            <label className="block text-gray-400 text-sm mb-2">Investment Amount (₹)</label>
                            <div className="relative">
                                <span className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400">₹</span>
                                <input
                                    type="number"
                                    value={investmentAmount}
                                    onChange={(e) => setInvestmentAmount(e.target.value)}
                                    placeholder="Enter amount invested"
                                    className="w-full bg-slate-800 border border-slate-600 rounded-lg px-4 py-3 pl-8 text-white focus:outline-none focus:border-blue-500"
                                />
                            </div>
                        </div>

                        {/* Buying Price Input */}
                        <div className="mb-4">
                            <label className="block text-gray-400 text-sm mb-2">Your Buying Price (₹)</label>
                            <div className="relative">
                                <span className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400">₹</span>
                                <input
                                    type="number"
                                    value={buyingPrice}
                                    onChange={(e) => setBuyingPrice(e.target.value)}
                                    placeholder={`Scanner suggested: ${selectedPrediction.entry_price}`}
                                    className="w-full bg-slate-800 border border-slate-600 rounded-lg px-4 py-3 pl-8 text-white focus:outline-none focus:border-blue-500"
                                />
                                <span className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-500 text-xs">
                                    Suggested: ₹{selectedPrediction.entry_price?.toFixed(0)}
                                </span>
                            </div>
                        </div>

                        {/* Quick Amount Buttons */}
                        <div className="flex gap-2 mb-4">
                            {[5000, 10000, 25000, 50000, 100000].map(amt => (
                                <button
                                    key={amt}
                                    onClick={() => setInvestmentAmount(amt)}
                                    className="flex-1 bg-slate-800 hover:bg-slate-700 text-gray-300 py-2 rounded text-xs"
                                >
                                    ₹{(amt / 1000).toFixed(0)}K
                                </button>
                            ))}
                        </div>

                        {/* Projected P&L */}
                        {investmentAmount && buyingPrice && (
                            <div className="bg-gradient-to-r from-green-900/30 to-blue-900/30 rounded-lg p-4 mb-4">
                                <p className="text-gray-400 text-xs mb-2">Projected Return (if target hit)</p>
                                <div className="flex justify-between items-center">
                                    <span className="text-green-400 text-2xl font-bold">
                                        +{formatPrice(investmentAmount * ((selectedPrediction.target_price - buyingPrice) / buyingPrice))}
                                    </span>
                                    <span className="text-green-400 text-sm">
                                        ({((selectedPrediction.target_price - buyingPrice) / buyingPrice * 100).toFixed(1)}%)
                                    </span>
                                </div>
                                <p className="text-gray-500 text-xs mt-2">
                                    {(investmentAmount / buyingPrice).toFixed(2)} shares × ₹{selectedPrediction.target_price?.toFixed(0)} target
                                </p>
                            </div>
                        )}

                        {/* Save Button */}
                        <div className="flex gap-3">
                            <button
                                onClick={() => setShowModal(false)}
                                className="flex-1 bg-slate-700 hover:bg-slate-600 text-white py-3 rounded-lg"
                            >
                                Cancel
                            </button>
                            <button
                                onClick={saveInvestment}
                                disabled={!investmentAmount}
                                className="flex-1 bg-gradient-to-r from-green-600 to-blue-600 hover:from-green-700 hover:to-blue-700 text-white py-3 rounded-lg font-semibold disabled:opacity-50"
                            >
                                💾 Save Investment
                            </button>
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
}

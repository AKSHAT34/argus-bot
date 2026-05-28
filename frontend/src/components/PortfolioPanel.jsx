import React, { useState, useEffect } from 'react';

const API_BASE = "http://localhost:8000/api";

export default function PortfolioPanel() {
    const [portfolio, setPortfolio] = useState(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);

    useEffect(() => {
        fetchPortfolio();
    }, []);

    const fetchPortfolio = async () => {
        setLoading(true);
        setError(null);
        try {
            const res = await fetch(`${API_BASE}/portfolio/summary`);
            const data = await res.json();

            if (data.error) {
                setError(data.error);
            } else {
                setPortfolio(data);
            }
        } catch (err) {
            console.error("Failed to fetch portfolio:", err);
            setError("Failed to connect to API");
        }
        setLoading(false);
    };

    const formatCurrency = (amount) => {
        return new Intl.NumberFormat('en-IN', {
            style: 'currency',
            currency: 'INR',
            maximumFractionDigits: 2
        }).format(amount);
    };

    const getPnLColor = (pnl) => {
        if (pnl > 0) return "text-green-400";
        if (pnl < 0) return "text-red-400";
        return "text-gray-400";
    };

    if (loading) {
        return (
            <div className="card bg-slate-800 border border-slate-700">
                <h2 className="text-xl font-bold text-gray-100 mb-4">💼 My Portfolio</h2>
                <div className="flex justify-center py-8">
                    <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-400"></div>
                </div>
            </div>
        );
    }

    if (error) {
        return (
            <div className="card bg-slate-800 border border-slate-700">
                <h2 className="text-xl font-bold text-gray-100 mb-4">💼 My Portfolio</h2>
                <div className="bg-red-900/30 border border-red-700 rounded-lg p-4 text-red-300">
                    <p className="font-bold">Error loading portfolio</p>
                    <p className="text-sm mt-1">{error}</p>
                    <button
                        onClick={fetchPortfolio}
                        className="mt-3 bg-red-700 hover:bg-red-600 text-white px-4 py-2 rounded text-sm"
                    >
                        Retry
                    </button>
                </div>
            </div>
        );
    }

    const holdings = portfolio?.holdings?.data || [];
    const funds = portfolio?.funds?.data || {};
    const profile = portfolio?.profile?.data || {};

    // Calculate totals
    let totalInvested = 0;
    let totalCurrent = 0;
    let totalPnL = 0;

    holdings.forEach(h => {
        const qty = h.quantity || 0;
        const avgPrice = h.average_price || 0;
        const ltp = h.last_traded_price || h.close_price || avgPrice;
        totalInvested += qty * avgPrice;
        totalCurrent += qty * ltp;
        totalPnL += h.pnl_absolute || 0;
    });

    return (
        <div className="card bg-gradient-to-br from-slate-800 to-slate-900 border border-slate-700">
            <div className="flex justify-between items-center mb-6">
                <h2 className="text-xl font-bold text-gray-100 flex items-center gap-2">
                    💼 My Portfolio
                    {portfolio?.is_live ? (
                        <span className="text-xs bg-green-600 text-green-100 px-2 py-1 rounded animate-pulse">LIVE</span>
                    ) : (
                        <span className="text-xs bg-yellow-600 text-yellow-100 px-2 py-1 rounded">DEMO</span>
                    )}
                </h2>
                <button
                    onClick={fetchPortfolio}
                    className="bg-blue-600 hover:bg-blue-700 text-white px-3 py-1 rounded text-sm"
                >
                    Refresh
                </button>
            </div>

            {/* User Profile */}
            {profile.name && (
                <div className="mb-6 p-4 bg-slate-900/50 rounded-lg border border-slate-700">
                    <div className="flex items-center gap-4">
                        <div className="w-12 h-12 bg-gradient-to-br from-blue-500 to-teal-400 rounded-full flex items-center justify-center text-xl font-bold">
                            {profile.name?.charAt(0) || '?'}
                        </div>
                        <div>
                            <p className="font-bold text-gray-100">{profile.name}</p>
                            <p className="text-sm text-gray-400">Client ID: {profile.client_id || 'N/A'}</p>
                        </div>
                    </div>
                </div>
            )}

            {/* Portfolio Summary */}
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
                <div className="bg-slate-900 rounded-lg p-4 border border-slate-700">
                    <p className="text-xs text-gray-400">Total Invested</p>
                    <p className="text-lg font-bold text-gray-100">{formatCurrency(totalInvested)}</p>
                </div>
                <div className="bg-slate-900 rounded-lg p-4 border border-slate-700">
                    <p className="text-xs text-gray-400">Current Value</p>
                    <p className="text-lg font-bold text-gray-100">{formatCurrency(totalCurrent)}</p>
                </div>
                <div className="bg-slate-900 rounded-lg p-4 border border-slate-700">
                    <p className="text-xs text-gray-400">Total P&L</p>
                    <p className={`text-lg font-bold ${getPnLColor(totalPnL)}`}>
                        {totalPnL >= 0 ? '+' : ''}{formatCurrency(totalPnL)}
                    </p>
                </div>
                <div className="bg-slate-900 rounded-lg p-4 border border-slate-700">
                    <p className="text-xs text-gray-400">Available Funds</p>
                    <p className="text-lg font-bold text-blue-400">
                        {formatCurrency(funds.available_margin || funds.net || 0)}
                    </p>
                </div>
            </div>

            {/* Holdings Table */}
            {holdings.length > 0 ? (
                <div>
                    <h3 className="text-sm font-bold text-gray-300 mb-3">Holdings ({holdings.length})</h3>
                    <div className="overflow-x-auto">
                        <table className="w-full text-left text-gray-300 text-sm">
                            <thead>
                                <tr className="border-b border-gray-700 text-gray-400 text-xs">
                                    <th className="py-2 px-2">Stock</th>
                                    <th className="py-2 px-2 text-right">Qty</th>
                                    <th className="py-2 px-2 text-right">Avg Price</th>
                                    <th className="py-2 px-2 text-right">LTP</th>
                                    <th className="py-2 px-2 text-right">Current Value</th>
                                    <th className="py-2 px-2 text-right">P&L</th>
                                    <th className="py-2 px-2 text-right">P&L %</th>
                                </tr>
                            </thead>
                            <tbody>
                                {holdings.map((holding, idx) => {
                                    const symbol = holding.trading_symbol?.replace('-EQ', '') || 'N/A';
                                    const qty = holding.quantity || 0;
                                    const avgPrice = holding.average_price || 0;
                                    const ltp = holding.last_traded_price || holding.close_price || avgPrice;
                                    const currentValue = holding.market_value || (qty * ltp);
                                    const pnl = holding.pnl_absolute || 0;
                                    const pnlPct = holding.pnl_percent || 0;

                                    return (
                                        <tr key={idx} className="border-b border-gray-800 hover:bg-slate-700/50">
                                            <td className="py-3 px-2 font-mono font-bold text-blue-400">{symbol}</td>
                                            <td className="py-3 px-2 text-right">{qty}</td>
                                            <td className="py-3 px-2 text-right">{formatCurrency(avgPrice)}</td>
                                            <td className="py-3 px-2 text-right">{formatCurrency(ltp)}</td>
                                            <td className="py-3 px-2 text-right">{formatCurrency(currentValue)}</td>
                                            <td className={`py-3 px-2 text-right font-bold ${getPnLColor(pnl)}`}>
                                                {pnl >= 0 ? '+' : ''}{formatCurrency(pnl)}
                                            </td>
                                            <td className={`py-3 px-2 text-right font-bold ${getPnLColor(pnlPct)}`}>
                                                {pnlPct >= 0 ? '+' : ''}{pnlPct.toFixed(2)}%
                                            </td>
                                        </tr>
                                    );
                                })}
                            </tbody>
                        </table>
                    </div>
                </div>
            ) : (
                <div className="text-center py-8 text-gray-400">
                    <p>No holdings found in your portfolio.</p>
                    <p className="text-sm mt-2">Holdings will appear here once you have stocks in your Demat account.</p>
                </div>
            )}
        </div>
    );
}

import React, { useState, useEffect } from 'react';

const API_BASE = "http://localhost:8000/api";

export default function CompletePortfolioPanel() {
    const [loading, setLoading] = useState(false);
    const [portfolio, setPortfolio] = useState(null);
    const [error, setError] = useState(null);
    const [activeTab, setActiveTab] = useState('all');

    const fetchPortfolio = async () => {
        setLoading(true);
        setError(null);

        try {
            const res = await fetch(`${API_BASE}/portfolio/complete`);
            const data = await res.json();
            setPortfolio(data);
        } catch (err) {
            setError("Failed to fetch portfolio");
        }
        setLoading(false);
    };

    useEffect(() => {
        fetchPortfolio();
    }, []);

    const formatINR = (amount) => {
        return new Intl.NumberFormat('en-IN', {
            style: 'currency',
            currency: 'INR',
            maximumFractionDigits: 0
        }).format(amount);
    };

    const formatUSD = (amount) => {
        return new Intl.NumberFormat('en-US', {
            style: 'currency',
            currency: 'USD',
            maximumFractionDigits: 2
        }).format(amount);
    };

    const getReturnColor = (pct) => pct >= 0 ? 'text-green-400' : 'text-red-400';

    // Calculate totals
    const getTotals = () => {
        if (!portfolio) return { invested: 0, current: 0, returns: 0 };

        let invested = 0, current = 0;

        // Indian equities
        if (portfolio.indian_equities?.holdings) {
            portfolio.indian_equities.holdings.forEach(h => {
                invested += h.invested_value || 0;
                current += h.current_value || 0;
            });
        }

        // Mutual funds
        if (portfolio.mutual_funds?.holdings) {
            portfolio.mutual_funds.holdings.forEach(h => {
                invested += h.invested_value || 0;
                current += h.current_value || 0;
            });
        }

        // US Stocks (convert to INR)
        if (portfolio.us_stocks?.holdings) {
            const rate = portfolio.us_stocks.inr_rate || 83.5;
            portfolio.us_stocks.holdings.forEach(h => {
                invested += (h.invested_value_usd || 0) * rate;
                current += (h.current_value_usd || 0) * rate;
            });
        }

        const returns = invested > 0 ? ((current - invested) / invested * 100) : 0;
        return { invested, current, returns };
    };

    const totals = getTotals();

    const tabs = [
        { id: 'all', label: '📊 Overview', icon: '📊' },
        { id: 'equities', label: '🇮🇳 Indian Equities', icon: '🇮🇳' },
        { id: 'mf', label: '📈 Mutual Funds', icon: '📈' },
        { id: 'us', label: '🇺🇸 US Stocks', icon: '🇺🇸' },
    ];

    return (
        <div className="bg-gradient-to-br from-slate-900 to-gray-900 border border-slate-700 rounded-xl p-6">
            {/* Header */}
            <div className="flex justify-between items-center mb-6">
                <div>
                    <h2 className="text-2xl font-bold text-gray-100 flex items-center gap-3">
                        💼 Complete Portfolio
                        <span className={`text-xs px-2 py-1 rounded ${portfolio?.is_live ? 'bg-green-600' : 'bg-yellow-600'}`}>
                            {portfolio?.is_live ? 'LIVE' : 'DEMO'}
                        </span>
                    </h2>
                    <p className="text-gray-400 text-sm mt-1">
                        Indian Equities + Mutual Funds + US Stocks
                    </p>
                </div>
                <button
                    onClick={fetchPortfolio}
                    disabled={loading}
                    className="bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-lg text-sm disabled:opacity-50"
                >
                    {loading ? '⟳ Loading...' : '🔄 Refresh'}
                </button>
            </div>

            {error && (
                <div className="mb-4 bg-red-900/30 border border-red-700 rounded-lg p-3 text-red-300 text-sm">
                    {error}
                </div>
            )}

            {portfolio && (
                <>
                    {/* Total Summary */}
                    <div className="grid grid-cols-4 gap-4 mb-6">
                        <div className="bg-slate-800/50 rounded-lg p-4 text-center">
                            <p className="text-xs text-gray-400">Total Invested</p>
                            <p className="text-xl font-bold text-gray-200">{formatINR(totals.invested)}</p>
                        </div>
                        <div className="bg-slate-800/50 rounded-lg p-4 text-center">
                            <p className="text-xs text-gray-400">Current Value</p>
                            <p className="text-xl font-bold text-gray-200">{formatINR(totals.current)}</p>
                        </div>
                        <div className="bg-slate-800/50 rounded-lg p-4 text-center">
                            <p className="text-xs text-gray-400">P&L</p>
                            <p className={`text-xl font-bold ${getReturnColor(totals.current - totals.invested)}`}>
                                {totals.current - totals.invested >= 0 ? '+' : ''}{formatINR(totals.current - totals.invested)}
                            </p>
                        </div>
                        <div className="bg-slate-800/50 rounded-lg p-4 text-center">
                            <p className="text-xs text-gray-400">Returns %</p>
                            <p className={`text-xl font-bold ${getReturnColor(totals.returns)}`}>
                                {totals.returns >= 0 ? '+' : ''}{totals.returns.toFixed(2)}%
                            </p>
                        </div>
                    </div>

                    {/* Tabs */}
                    <div className="flex gap-2 mb-4 border-b border-slate-700 pb-2">
                        {tabs.map(tab => (
                            <button
                                key={tab.id}
                                onClick={() => setActiveTab(tab.id)}
                                className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${activeTab === tab.id
                                        ? 'bg-blue-600 text-white'
                                        : 'bg-slate-800 text-gray-400 hover:bg-slate-700'
                                    }`}
                            >
                                {tab.label}
                            </button>
                        ))}
                    </div>

                    {/* Overview Tab */}
                    {activeTab === 'all' && (
                        <div className="grid grid-cols-3 gap-4">
                            {/* Indian Equities Card */}
                            <div className="bg-gradient-to-br from-orange-900/30 to-slate-900 rounded-lg p-4 border border-orange-700/50">
                                <h3 className="text-sm font-bold text-orange-300 mb-3 flex items-center gap-2">
                                    🇮🇳 Indian Equities
                                </h3>
                                <div className="space-y-2">
                                    <p className="text-2xl font-bold text-gray-200">
                                        {portfolio.indian_equities?.holdings?.length || 0} stocks
                                    </p>
                                    <p className="text-xs text-gray-400">
                                        {portfolio.indian_equities?.error || 'Connected to Demat'}
                                    </p>
                                </div>
                            </div>

                            {/* Mutual Funds Card */}
                            <div className="bg-gradient-to-br from-blue-900/30 to-slate-900 rounded-lg p-4 border border-blue-700/50">
                                <h3 className="text-sm font-bold text-blue-300 mb-3 flex items-center gap-2">
                                    📈 Mutual Funds
                                </h3>
                                <div className="space-y-2">
                                    <p className="text-2xl font-bold text-gray-200">
                                        {portfolio.mutual_funds?.current_value
                                            ? formatINR(portfolio.mutual_funds.current_value)
                                            : `${portfolio.mutual_funds?.holdings?.length || 0} schemes`}
                                    </p>
                                    <p className={`text-sm ${getReturnColor(portfolio.mutual_funds?.total_returns_pct || 0)}`}>
                                        {portfolio.mutual_funds?.total_returns_pct
                                            ? `+${portfolio.mutual_funds.total_returns_pct}% returns`
                                            : portfolio.mutual_funds?.source === 'demo' ? 'Demo data' : ''}
                                    </p>
                                </div>
                            </div>

                            {/* US Stocks Card */}
                            <div className="bg-gradient-to-br from-green-900/30 to-slate-900 rounded-lg p-4 border border-green-700/50">
                                <h3 className="text-sm font-bold text-green-300 mb-3 flex items-center gap-2">
                                    🇺🇸 US Stocks
                                </h3>
                                <div className="space-y-2">
                                    <p className="text-2xl font-bold text-gray-200">
                                        {portfolio.us_stocks?.current_value_usd
                                            ? formatUSD(portfolio.us_stocks.current_value_usd)
                                            : `${portfolio.us_stocks?.holdings?.length || 0} stocks`}
                                    </p>
                                    <p className={`text-sm ${getReturnColor(portfolio.us_stocks?.total_returns_pct || 0)}`}>
                                        {portfolio.us_stocks?.total_returns_pct
                                            ? `+${portfolio.us_stocks.total_returns_pct}% returns`
                                            : portfolio.us_stocks?.source === 'demo' ? 'Demo data' : ''}
                                    </p>
                                </div>
                            </div>
                        </div>
                    )}

                    {/* Indian Equities Tab */}
                    {activeTab === 'equities' && (
                        <div className="bg-slate-800/30 rounded-lg p-4">
                            <h3 className="text-sm font-bold text-gray-300 mb-3">🇮🇳 Indian Equities</h3>
                            {portfolio.indian_equities?.error ? (
                                <p className="text-gray-400">{portfolio.indian_equities.error}</p>
                            ) : portfolio.indian_equities?.holdings?.length > 0 ? (
                                <table className="w-full text-sm">
                                    <thead>
                                        <tr className="border-b border-gray-700 text-gray-400 text-xs">
                                            <th className="py-2 text-left">Stock</th>
                                            <th className="py-2 text-right">Qty</th>
                                            <th className="py-2 text-right">Avg</th>
                                            <th className="py-2 text-right">LTP</th>
                                            <th className="py-2 text-right">P&L</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {portfolio.indian_equities.holdings.map((h, i) => (
                                            <tr key={i} className="border-b border-gray-800">
                                                <td className="py-2 font-mono font-bold text-blue-400">{h.symbol || h.tradingsymbol}</td>
                                                <td className="py-2 text-right">{h.quantity}</td>
                                                <td className="py-2 text-right">{formatINR(h.average_price || h.avg_price)}</td>
                                                <td className="py-2 text-right">{formatINR(h.last_price || h.ltp)}</td>
                                                <td className={`py-2 text-right ${getReturnColor(h.pnl || 0)}`}>
                                                    {formatINR(h.pnl || 0)}
                                                </td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            ) : (
                                <p className="text-gray-400">No holdings found</p>
                            )}
                        </div>
                    )}

                    {/* Mutual Funds Tab */}
                    {activeTab === 'mf' && (
                        <div className="bg-slate-800/30 rounded-lg p-4">
                            <h3 className="text-sm font-bold text-gray-300 mb-3">
                                📈 Mutual Funds
                                {portfolio.mutual_funds?.source === 'demo' &&
                                    <span className="ml-2 text-xs text-yellow-400">(Demo Data)</span>
                                }
                            </h3>
                            {portfolio.mutual_funds?.holdings?.length > 0 ? (
                                <div className="space-y-3">
                                    {portfolio.mutual_funds.holdings.map((mf, i) => (
                                        <div key={i} className="bg-slate-900/50 rounded-lg p-3 flex justify-between items-center">
                                            <div>
                                                <p className="font-medium text-gray-200">{mf.scheme_name}</p>
                                                <p className="text-xs text-gray-400">
                                                    {mf.category} | {mf.units} units @ ₹{mf.nav}
                                                </p>
                                            </div>
                                            <div className="text-right">
                                                <p className="font-bold text-gray-200">{formatINR(mf.current_value)}</p>
                                                <p className={`text-sm ${getReturnColor(mf.returns_pct)}`}>
                                                    {mf.returns_pct >= 0 ? '+' : ''}{mf.returns_pct}%
                                                </p>
                                            </div>
                                        </div>
                                    ))}
                                    <div className="border-t border-gray-700 pt-3 flex justify-between">
                                        <span className="text-gray-400">Total</span>
                                        <div className="text-right">
                                            <p className="font-bold text-gray-200">{formatINR(portfolio.mutual_funds.current_value)}</p>
                                            <p className={`text-sm ${getReturnColor(portfolio.mutual_funds.total_returns_pct)}`}>
                                                +{portfolio.mutual_funds.total_returns_pct}%
                                            </p>
                                        </div>
                                    </div>
                                </div>
                            ) : (
                                <p className="text-gray-400">{portfolio.mutual_funds?.error || 'No mutual funds found'}</p>
                            )}
                        </div>
                    )}

                    {/* US Stocks Tab */}
                    {activeTab === 'us' && (
                        <div className="bg-slate-800/30 rounded-lg p-4">
                            <h3 className="text-sm font-bold text-gray-300 mb-3">
                                🇺🇸 US Stocks
                                {portfolio.us_stocks?.source === 'demo' &&
                                    <span className="ml-2 text-xs text-yellow-400">(Demo Data)</span>
                                }
                            </h3>
                            {portfolio.us_stocks?.holdings?.length > 0 ? (
                                <div className="space-y-3">
                                    {portfolio.us_stocks.holdings.map((stock, i) => (
                                        <div key={i} className="bg-slate-900/50 rounded-lg p-3 flex justify-between items-center">
                                            <div>
                                                <p className="font-mono font-bold text-green-400">{stock.symbol}</p>
                                                <p className="text-xs text-gray-400">
                                                    {stock.name} | {stock.shares} shares
                                                </p>
                                            </div>
                                            <div className="text-right">
                                                <p className="font-bold text-gray-200">{formatUSD(stock.current_value_usd)}</p>
                                                <p className={`text-sm ${getReturnColor(stock.returns_pct)}`}>
                                                    {stock.returns_pct >= 0 ? '+' : ''}{stock.returns_pct}%
                                                </p>
                                            </div>
                                        </div>
                                    ))}
                                    <div className="border-t border-gray-700 pt-3">
                                        <div className="flex justify-between mb-2">
                                            <span className="text-gray-400">Total (USD)</span>
                                            <span className="font-bold text-gray-200">{formatUSD(portfolio.us_stocks.current_value_usd)}</span>
                                        </div>
                                        <div className="flex justify-between">
                                            <span className="text-gray-400">Total (INR @ ₹{portfolio.us_stocks.inr_rate})</span>
                                            <span className="font-bold text-gray-200">{formatINR(portfolio.us_stocks.current_value_inr)}</span>
                                        </div>
                                    </div>
                                </div>
                            ) : (
                                <p className="text-gray-400">{portfolio.us_stocks?.error || 'No US stocks found'}</p>
                            )}
                        </div>
                    )}
                </>
            )}

            {!portfolio && !loading && (
                <div className="text-center py-8 text-gray-400">
                    <p className="text-4xl mb-2">💼</p>
                    <p>Click Refresh to load portfolio</p>
                </div>
            )}
        </div>
    );
}

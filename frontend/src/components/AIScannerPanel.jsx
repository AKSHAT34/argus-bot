import React, { useState } from 'react';

const API_BASE = "http://localhost:8000/api";

export default function AIScannerPanel() {
    const [scanning, setScanning] = useState(false);
    const [progress, setProgress] = useState([]);
    const [results, setResults] = useState(null);
    const [error, setError] = useState(null);
    const [showStrategies, setShowStrategies] = useState(false);

    const runScan = async () => {
        setScanning(true);
        setProgress([]);
        setResults(null);
        setError(null);

        setProgress([{ step: "Initializing AI Scanner v6.0...", status: "in_progress" }]);

        try {
            const res = await fetch(`${API_BASE}/ai-scan`, { method: 'POST' });
            const data = await res.json();

            if (data.error) {
                setError(data.error);
            } else {
                setResults(data);
                setProgress(data.progress_log || []);
            }
        } catch (err) {
            setError("Scan failed. Check backend.");
        }
        setScanning(false);
    };

    const formatCurrency = (amount) => {
        return new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(amount);
    };

    const getScoreColor = (score) => score >= 55 ? "text-green-400" : score >= 35 ? "text-yellow-400" : "text-red-400";

    // Timeframe recommendation card
    const TimeframeCard = ({ rec, color, icon, bgGradient }) => {
        if (!rec) return null;
        return (
            <div className={`${bgGradient} rounded-xl p-5 border-2 ${color}`}>
                <div className="flex justify-between items-start mb-3">
                    <div>
                        <h4 className="text-sm font-bold text-gray-300 flex items-center gap-2">
                            {icon} {rec.timeframe} Investment
                        </h4>
                        <p className="text-2xl font-bold text-white font-mono">{rec.ticker?.replace('.NS', '')}</p>
                        <p className="text-xs text-gray-400">{rec.category} • {rec.volatility_pct}% volatility</p>
                    </div>
                    <div className="text-right">
                        <span className={`px-3 py-1 rounded-lg font-bold ${rec.action === 'BUY' ? 'bg-green-600' : 'bg-yellow-600'}`}>
                            {rec.action}
                        </span>
                        <p className="text-lg font-bold text-green-400 mt-1">{rec.target_return}</p>
                    </div>
                </div>

                <div className="grid grid-cols-4 gap-2 text-center mb-3">
                    <div className="bg-slate-900/50 rounded p-2">
                        <p className="text-xs text-gray-400">Entry</p>
                        <p className="text-sm font-bold">{formatCurrency(rec.current_price)}</p>
                    </div>
                    <div className="bg-slate-900/50 rounded p-2">
                        <p className="text-xs text-gray-400">Target</p>
                        <p className="text-sm font-bold text-green-400">{formatCurrency(rec.target_price)}</p>
                    </div>
                    <div className="bg-slate-900/50 rounded p-2">
                        <p className="text-xs text-gray-400">Stop Loss</p>
                        <p className="text-sm font-bold text-red-400">{formatCurrency(rec.stop_loss)}</p>
                    </div>
                    <div className="bg-slate-900/50 rounded p-2">
                        <p className="text-xs text-gray-400">R:R</p>
                        <p className="text-sm font-bold text-blue-400">{rec.risk_reward_ratio}:1</p>
                    </div>
                </div>

                <div className="flex justify-between items-center text-xs">
                    <span className="text-gray-400">
                        Win Rate: <span className={rec.backtest?.historical_win_rate >= 70 ? 'text-green-400' : 'text-yellow-400'}>
                            {rec.backtest?.historical_win_rate}%
                        </span> ({rec.backtest?.total_signals_tested} signals)
                    </span>
                    <span className="text-gray-400">~{rec.estimated_days} days</span>
                </div>
            </div>
        );
    };

    return (
        <div className="bg-gradient-to-br from-purple-900/50 to-slate-900 border border-purple-700/50 rounded-xl p-6">
            {/* Header */}
            <div className="flex justify-between items-center mb-6">
                <div>
                    <h2 className="text-2xl font-bold text-gray-100 flex items-center gap-3">
                        🤖 Advanced AI Market Scanner
                        <span className="text-xs bg-purple-700 px-2 py-1 rounded">v6.0 Timeframe</span>
                    </h2>
                    <p className="text-gray-400 text-sm mt-1">
                        400 Stocks • 13 Strategies • 1 Week / 1 Month / 3 Month Picks
                    </p>
                </div>
                <div className="flex gap-3">
                    <button
                        onClick={() => setShowStrategies(!showStrategies)}
                        className="bg-slate-700 hover:bg-slate-600 text-white px-4 py-2 rounded-lg text-sm"
                    >
                        {showStrategies ? "Hide" : "Show"} Strategies
                    </button>
                    <button
                        onClick={runScan}
                        disabled={scanning}
                        className="bg-gradient-to-r from-purple-600 to-pink-500 hover:from-purple-700 hover:to-pink-600 text-white px-8 py-4 rounded-xl font-bold text-lg shadow-lg disabled:opacity-50 flex items-center gap-2"
                    >
                        {scanning ? <><svg className="animate-spin h-6 w-6" viewBox="0 0 24 24"><circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" /></svg> Scanning 400 Stocks...</> : <>🚀 Run Timeframe Scan</>}
                    </button>
                </div>
            </div>

            {/* Strategies Panel */}
            {showStrategies && (
                <div className="mb-6 bg-slate-900/50 rounded-lg p-4 border border-slate-700">
                    <h3 className="text-sm font-bold text-gray-300 mb-3">📊 13 Analysis Strategies</h3>
                    <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
                        {[
                            { name: "RSI Analysis", icon: "📈" },
                            { name: "MACD Crossover", icon: "📉" },
                            { name: "Bollinger Bands", icon: "〰️" },
                            { name: "Volume Analysis", icon: "📊" },
                            { name: "Trend Strength", icon: "📐" },
                            { name: "Chart Patterns", icon: "🔺" },
                            { name: "Support/Resistance", icon: "🎯" },
                            { name: "ATR Stop Loss", icon: "🛑" },
                            { name: "Swing Potential", icon: "💹" },
                            { name: "Sentiment Score", icon: "😊" },
                            { name: "ML Confidence", icon: "🧠" },
                            { name: "Backtest Validation", icon: "✅" },
                            { name: "Timeframe Optimization", icon: "⏱️", highlight: true },
                        ].map((s, i) => (
                            <div key={i} className={`rounded p-2 text-xs flex items-center gap-2 ${s.highlight ? 'bg-purple-800/50 border border-purple-600' : 'bg-slate-800'}`}>
                                <span>{s.icon}</span>
                                <span className={s.highlight ? "text-purple-300 font-bold" : "text-gray-300"}>{s.name}</span>
                            </div>
                        ))}
                    </div>
                </div>
            )}

            {/* Progress */}
            {progress.length > 0 && (
                <div className="mb-6 bg-slate-900/50 rounded-lg p-4 border border-slate-700 max-h-40 overflow-y-auto">
                    <div className="space-y-1">
                        {progress.slice(-10).map((p, i) => (
                            <div key={i} className="flex items-center gap-2 text-xs">
                                <span className={`w-3 h-3 rounded-full ${p.status === 'completed' ? 'bg-green-600' : 'bg-blue-600 animate-pulse'}`}></span>
                                <span className="text-gray-300">{p.step}</span>
                            </div>
                        ))}
                    </div>
                </div>
            )}

            {error && <div className="mb-6 bg-red-900/30 border border-red-700 rounded-lg p-4 text-red-300">{error}</div>}

            {results && (
                <div className="space-y-6">
                    {/* Scan Summary */}
                    <div className="flex justify-center gap-6 text-sm text-gray-400 bg-slate-900/50 rounded-lg p-3">
                        <span>📊 {results.total_stocks_scanned} stocks analyzed</span>
                        <span>🏢 Large Cap + Mid Cap + Small Cap + Volatile</span>
                        <span>⏱️ {results.model_version}</span>
                    </div>

                    {/* Market Sentiment */}
                    {results.market_sentiment && (
                        <div className="bg-slate-900/50 rounded-lg p-4 border border-slate-700 flex items-center justify-between">
                            <div className="flex items-center gap-3">
                                <span className="text-4xl">{results.market_sentiment.emoji}</span>
                                <div>
                                    <p className="text-lg font-bold text-gray-200">Market Sentiment</p>
                                    <p className={`text-xl font-bold ${results.market_sentiment.score >= 65 ? 'text-green-400' : 'text-yellow-400'}`}>
                                        {results.market_sentiment.sentiment} ({results.market_sentiment.score}/100)
                                    </p>
                                </div>
                            </div>
                            {results.llm_insight && (
                                <div className="max-w-md text-right">
                                    <p className="text-xs text-gray-400">AI Insight</p>
                                    <p className="text-sm text-gray-300">{results.llm_insight.insight?.slice(0, 100)}...</p>
                                </div>
                            )}
                        </div>
                    )}

                    {/* 🎯 MAIN FEATURE: Three Timeframe Recommendations */}
                    {results.timeframe_recommendations && (
                        <div>
                            <h3 className="text-lg font-bold text-gray-100 mb-4 flex items-center gap-2">
                                🎯 Investment Recommendations by Timeframe
                                <span className="text-xs bg-green-600 px-2 py-1 rounded">Target: 20%+ Returns</span>
                            </h3>

                            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                                <TimeframeCard
                                    rec={results.timeframe_recommendations["1_week"]}
                                    color="border-orange-500"
                                    bgGradient="bg-gradient-to-br from-orange-900/40 to-slate-900"
                                    icon="⚡"
                                />
                                <TimeframeCard
                                    rec={results.timeframe_recommendations["1_month"]}
                                    color="border-blue-500"
                                    bgGradient="bg-gradient-to-br from-blue-900/40 to-slate-900"
                                    icon="📅"
                                />
                                <TimeframeCard
                                    rec={results.timeframe_recommendations["3_months"]}
                                    color="border-green-500"
                                    bgGradient="bg-gradient-to-br from-green-900/40 to-slate-900"
                                    icon="📈"
                                />
                            </div>
                        </div>
                    )}

                    {/* All Picks by Timeframe */}
                    <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                        {/* 1 Week Picks */}
                        {results.week_picks?.length > 0 && (
                            <div className="bg-orange-900/20 rounded-lg p-4 border border-orange-700">
                                <h4 className="text-sm font-bold text-orange-300 mb-2">⚡ 1 Week Picks (High Volatility)</h4>
                                <div className="space-y-2">
                                    {results.week_picks.slice(0, 5).map((s, i) => (
                                        <div key={s.ticker} className="flex justify-between items-center text-xs bg-slate-900/50 rounded p-2">
                                            <div>
                                                <span className="font-mono font-bold text-orange-400">{s.ticker.replace('.NS', '')}</span>
                                                <span className="text-gray-500 ml-2">{s.volatility_pct}% vol</span>
                                            </div>
                                            <div className="text-right">
                                                <span className="text-green-400">{formatCurrency(s.current_price)}</span>
                                            </div>
                                        </div>
                                    ))}
                                </div>
                            </div>
                        )}

                        {/* 1 Month Picks */}
                        {results.month_picks?.length > 0 && (
                            <div className="bg-blue-900/20 rounded-lg p-4 border border-blue-700">
                                <h4 className="text-sm font-bold text-blue-300 mb-2">📅 1 Month Picks (Balanced)</h4>
                                <div className="space-y-2">
                                    {results.month_picks.slice(0, 5).map((s, i) => (
                                        <div key={s.ticker} className="flex justify-between items-center text-xs bg-slate-900/50 rounded p-2">
                                            <div>
                                                <span className="font-mono font-bold text-blue-400">{s.ticker.replace('.NS', '')}</span>
                                                <span className="text-gray-500 ml-2">~{s.estimated_days}d</span>
                                            </div>
                                            <div className="text-right">
                                                <span className="text-green-400">{formatCurrency(s.current_price)}</span>
                                            </div>
                                        </div>
                                    ))}
                                </div>
                            </div>
                        )}

                        {/* 3 Month Picks */}
                        {results.quarter_picks?.length > 0 && (
                            <div className="bg-green-900/20 rounded-lg p-4 border border-green-700">
                                <h4 className="text-sm font-bold text-green-300 mb-2">📈 3 Month Picks (Best R:R)</h4>
                                <div className="space-y-2">
                                    {results.quarter_picks.slice(0, 5).map((s, i) => (
                                        <div key={s.ticker} className="flex justify-between items-center text-xs bg-slate-900/50 rounded p-2">
                                            <div>
                                                <span className="font-mono font-bold text-green-400">{s.ticker.replace('.NS', '')}</span>
                                                <span className="text-gray-500 ml-2">{s.risk_reward_ratio}:1 R:R</span>
                                            </div>
                                            <div className="text-right">
                                                <span className="text-green-400">{formatCurrency(s.current_price)}</span>
                                            </div>
                                        </div>
                                    ))}
                                </div>
                            </div>
                        )}
                    </div>

                    {/* Top 15 Overall */}
                    {results.top_picks?.length > 0 && (
                        <div className="bg-slate-900/50 rounded-lg p-4 border border-slate-700">
                            <h3 className="text-sm font-bold text-gray-300 mb-3">📊 Top 15 Overall Picks</h3>
                            <div className="overflow-x-auto">
                                <table className="w-full text-left text-gray-300 text-xs">
                                    <thead>
                                        <tr className="border-b border-gray-700 text-gray-400">
                                            <th className="py-2 px-2">#</th>
                                            <th className="py-2 px-2">Stock</th>
                                            <th className="py-2 px-2">Category</th>
                                            <th className="py-2 px-2 text-center">Score</th>
                                            <th className="py-2 px-2 text-center">Vol%</th>
                                            <th className="py-2 px-2 text-right">Entry</th>
                                            <th className="py-2 px-2 text-right text-green-400">Target 20%</th>
                                            <th className="py-2 px-2 text-right text-red-400">SL</th>
                                            <th className="py-2 px-2">Days</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {results.top_picks.slice(0, 15).map((s, i) => (
                                            <tr key={s.ticker} className="border-b border-gray-800 hover:bg-slate-700/50">
                                                <td className="py-2 px-2 font-bold text-purple-400">#{i + 1}</td>
                                                <td className="py-2 px-2 font-mono font-bold text-blue-400">{s.ticker.replace('.NS', '')}</td>
                                                <td className="py-2 px-2 text-gray-500">{s.category}</td>
                                                <td className="py-2 px-2 text-center"><span className={getScoreColor(s.score)}>{s.score}</span></td>
                                                <td className="py-2 px-2 text-center text-orange-400">{s.volatility_pct}%</td>
                                                <td className="py-2 px-2 text-right">{formatCurrency(s.current_price)}</td>
                                                <td className="py-2 px-2 text-right text-green-400">{formatCurrency(s.target_20pct)}</td>
                                                <td className="py-2 px-2 text-right text-red-400">{formatCurrency(s.stop_loss?.stop_loss)}</td>
                                                <td className="py-2 px-2">~{s.estimated_days}d</td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        </div>
                    )}

                    {/* Footer */}
                    <div className="text-center text-gray-500 text-xs">
                        🕐 Completed at {results.completed_at ? new Date(results.completed_at).toLocaleTimeString() : ''}
                    </div>
                </div>
            )}

            {/* Empty State */}
            {!scanning && !results && !error && (
                <div className="text-center py-12 text-gray-400">
                    <p className="text-5xl mb-4">🤖</p>
                    <p className="text-xl font-bold">AI Scanner v6.0 - Timeframe Edition</p>
                    <p className="text-sm mt-2 max-w-lg mx-auto">
                        Scans <strong>400 stocks</strong> (Large/Mid/Small Cap + Volatile) and gives you
                        the <strong>best picks for 1 Week, 1 Month, and 3 Month</strong> investments targeting 20%+ returns.
                    </p>
                    <button onClick={runScan} className="mt-6 bg-purple-600 hover:bg-purple-700 text-white px-6 py-3 rounded-lg font-bold">
                        🚀 Start Timeframe Scan
                    </button>
                </div>
            )}
        </div>
    );
}

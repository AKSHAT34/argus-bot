import React from 'react';

export default function RecommendationsPanel({ data }) {
    if (!data || !data.stock_suggestions || data.stock_suggestions.length === 0) {
        return (
            <div className="card bg-slate-800 border border-slate-700">
                <h2 className="text-xl font-bold text-gray-100 mb-4">📊 AI Recommendations</h2>
                <p className="text-gray-400 text-center py-8">
                    Click "Scan Market" to get AI-powered stock recommendations
                </p>
            </div>
        );
    }

    const getRecommendationColor = (rec) => {
        if (rec === "BUY") return "text-green-400 bg-green-900/30";
        if (rec === "SELL") return "text-red-400 bg-red-900/30";
        return "text-yellow-400 bg-yellow-900/30";
    };

    const getConvictionBar = (conviction) => {
        const width = Math.round(conviction * 100);
        let color = "bg-yellow-500";
        if (conviction >= 0.7) color = "bg-green-500";
        if (conviction < 0.4) color = "bg-red-500";
        return (
            <div className="w-full bg-slate-700 rounded-full h-2">
                <div className={`${color} h-2 rounded-full transition-all`} style={{ width: `${width}%` }}></div>
            </div>
        );
    };

    return (
        <div className="card bg-slate-800 border border-slate-700">
            <div className="flex justify-between items-center mb-4">
                <h2 className="text-xl font-bold text-gray-100 flex items-center gap-2">
                    📊 AI Recommendations
                </h2>
                <div className="text-sm text-gray-400">
                    {data.timestamp && `Updated: ${new Date(data.timestamp).toLocaleTimeString()}`}
                </div>
            </div>

            {/* Strategy Allocation */}
            {data.strategy_allocation && (
                <div className="mb-6 p-4 bg-slate-900 rounded-lg">
                    <h3 className="text-sm font-semibold text-gray-300 mb-2">Strategy Allocation</h3>
                    <div className="flex gap-4">
                        {Object.entries(data.strategy_allocation).map(([strat, weight]) => (
                            <div key={strat} className="flex-1">
                                <div className="flex justify-between text-xs text-gray-400 mb-1">
                                    <span>{strat}</span>
                                    <span>{Math.round(weight * 100)}%</span>
                                </div>
                                <div className="w-full bg-slate-700 rounded-full h-3">
                                    <div
                                        className="bg-gradient-to-r from-blue-500 to-teal-400 h-3 rounded-full transition-all"
                                        style={{ width: `${weight * 100}%` }}
                                    ></div>
                                </div>
                            </div>
                        ))}
                    </div>
                </div>
            )}

            {/* Stock Suggestions Table */}
            <div className="overflow-x-auto">
                <table className="w-full text-left text-gray-300 text-sm">
                    <thead>
                        <tr className="border-b border-gray-700 text-gray-400">
                            <th className="py-3 px-2">Stock</th>
                            <th className="py-3 px-2">Action</th>
                            <th className="py-3 px-2">Strategy</th>
                            <th className="py-3 px-2">Conviction</th>
                            <th className="py-3 px-2 text-center">1M</th>
                            <th className="py-3 px-2 text-center">3M</th>
                            <th className="py-3 px-2 text-center">1Y</th>
                            <th className="py-3 px-2">Reason</th>
                        </tr>
                    </thead>
                    <tbody>
                        {data.stock_suggestions.map((stock, idx) => (
                            <tr key={stock.ticker} className="border-b border-gray-800 hover:bg-slate-700/50 transition-colors">
                                <td className="py-3 px-2 font-mono font-bold text-blue-400">
                                    {stock.ticker.replace('.NS', '')}
                                </td>
                                <td className="py-3 px-2">
                                    <span className={`px-2 py-1 rounded-md font-bold text-xs ${getRecommendationColor(stock.recommendation)}`}>
                                        {stock.recommendation}
                                    </span>
                                </td>
                                <td className="py-3 px-2 text-xs">{stock.best_strategy}</td>
                                <td className="py-3 px-2 w-24">
                                    {getConvictionBar(stock.conviction)}
                                    <span className="text-xs text-gray-500">{Math.round(stock.conviction * 100)}%</span>
                                </td>
                                <td className={`py-3 px-2 text-center font-mono ${stock.potential_returns["1M"] >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                                    {stock.potential_returns["1M"] >= 0 ? '+' : ''}{stock.potential_returns["1M"]}%
                                </td>
                                <td className={`py-3 px-2 text-center font-mono ${stock.potential_returns["3M"] >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                                    {stock.potential_returns["3M"] >= 0 ? '+' : ''}{stock.potential_returns["3M"]}%
                                </td>
                                <td className={`py-3 px-2 text-center font-mono ${stock.potential_returns["1Y"] >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                                    {stock.potential_returns["1Y"] >= 0 ? '+' : ''}{stock.potential_returns["1Y"]}%
                                </td>
                                <td className="py-3 px-2 text-xs text-gray-400 max-w-xs truncate" title={stock.reason}>
                                    {stock.reason}
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>

            {/* Top Picks Summary */}
            <div className="mt-6 p-4 bg-gradient-to-r from-green-900/30 to-teal-900/30 rounded-lg border border-green-800/50">
                <h3 className="text-sm font-semibold text-green-300 mb-2">🏆 Top Picks</h3>
                <div className="flex flex-wrap gap-2">
                    {data.stock_suggestions
                        .filter(s => s.recommendation === "BUY")
                        .slice(0, 5)
                        .map(s => (
                            <span key={s.ticker} className="px-3 py-1 bg-green-800/50 text-green-300 rounded-full text-sm font-mono">
                                {s.ticker.replace('.NS', '')} ({s.potential_returns["1Y"]}%)
                            </span>
                        ))
                    }
                    {data.stock_suggestions.filter(s => s.recommendation === "BUY").length === 0 && (
                        <span className="text-gray-400 text-sm">No strong BUY signals currently</span>
                    )}
                </div>
            </div>
        </div>
    );
}

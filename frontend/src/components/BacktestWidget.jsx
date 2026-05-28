import React, { useState } from 'react';

const BacktestWidget = () => {
    const [loading, setLoading] = useState(false);
    const [results, setResults] = useState(null);

    const runBacktest = async () => {
        setLoading(true);
        try {
            const res = await fetch('http://localhost:8000/api/backtest/run', { method: 'POST' });
            const data = await res.json();
            setResults(data.results);
        } catch (error) {
            console.error("Backtest failed", error);
        }
        setLoading(false);
    };

    return (
        <div className="card mt-6">
            <div className="flex justify-between items-center mb-4">
                <h2 className="text-xl font-bold text-gray-100">AI Learning: Strategy Optimization</h2>
                <button
                    onClick={runBacktest}
                    disabled={loading}
                    className="bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-lg font-semibold disabled:opacity-50"
                >
                    {loading ? "Running Simulation..." : "Run Batch Backtest (10 Stocks)"}
                </button>
            </div>

            {results && (
                <div className="overflow-x-auto">
                    <table className="w-full text-left text-gray-300">
                        <thead>
                            <tr className="border-b border-gray-700">
                                <th className="py-2">Ticker</th>
                                <th className="py-2">Best Strategy</th>
                                <th className="py-2">Return %</th>
                                <th className="py-2">Trades</th>
                            </tr>
                        </thead>
                        <tbody>
                            {results.map((r) => (
                                <tr key={r.ticker} className="border-b border-gray-800 last:border-0 hover:bg-gray-800">
                                    <td className="py-2 font-mono text-blue-400">{r.ticker}</td>
                                    <td className="py-2">{r.best_strategy}</td>
                                    <td className={`py-2 font-bold ${r.return_pct > 0 ? 'text-green-400' : 'text-red-400'}`}>
                                        {r.return_pct.toFixed(2)}%
                                    </td>
                                    <td className="py-2">{r.trades}</td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            )}
        </div>
    );
};

export default BacktestWidget;

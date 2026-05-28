import React, { useState, useEffect } from 'react';

const API_BASE = "http://localhost:8000/api";

export default function LivePricesPanel() {
    const [prices, setPrices] = useState(null);
    const [loading, setLoading] = useState(false);
    const [lastUpdate, setLastUpdate] = useState(null);
    const [autoRefresh, setAutoRefresh] = useState(false);

    const fetchPrices = async () => {
        setLoading(true);
        try {
            const res = await fetch(`${API_BASE}/prices`);
            const data = await res.json();
            setPrices(data);
            setLastUpdate(new Date().toLocaleTimeString());
        } catch (err) {
            console.error("Failed to fetch prices:", err);
        }
        setLoading(false);
    };

    useEffect(() => {
        fetchPrices();
    }, []);

    useEffect(() => {
        let interval;
        if (autoRefresh) {
            interval = setInterval(fetchPrices, 5000); // Refresh every 5 seconds
        }
        return () => clearInterval(interval);
    }, [autoRefresh]);

    const formatPrice = (price) => {
        return new Intl.NumberFormat('en-IN', {
            style: 'currency',
            currency: 'INR',
            minimumFractionDigits: 2
        }).format(price);
    };

    const getChangeColor = (change) => {
        if (change > 0) return "text-green-400";
        if (change < 0) return "text-red-400";
        return "text-gray-400";
    };

    if (!prices || !prices.prices) {
        return (
            <div className="card bg-slate-800 border border-slate-700">
                <h2 className="text-xl font-bold text-gray-100 mb-4">📈 Live Prices</h2>
                <p className="text-gray-400 text-center py-8">Loading prices...</p>
            </div>
        );
    }

    const priceEntries = Object.entries(prices.prices);

    return (
        <div className="card bg-slate-800 border border-slate-700">
            <div className="flex justify-between items-center mb-4">
                <h2 className="text-xl font-bold text-gray-100 flex items-center gap-2">
                    📈 Live Prices
                    {prices.source === "demo" && (
                        <span className="text-xs bg-yellow-600 text-yellow-100 px-2 py-1 rounded">DEMO</span>
                    )}
                    {prices.source === "indstocks" && (
                        <span className="text-xs bg-green-600 text-green-100 px-2 py-1 rounded">LIVE</span>
                    )}
                </h2>
                <div className="flex items-center gap-3">
                    <label className="flex items-center gap-2 text-sm text-gray-400 cursor-pointer">
                        <input
                            type="checkbox"
                            checked={autoRefresh}
                            onChange={(e) => setAutoRefresh(e.target.checked)}
                            className="rounded"
                        />
                        Auto-refresh
                    </label>
                    <button
                        onClick={fetchPrices}
                        disabled={loading}
                        className="bg-blue-600 hover:bg-blue-700 text-white px-3 py-1 rounded text-sm disabled:opacity-50"
                    >
                        {loading ? "..." : "Refresh"}
                    </button>
                </div>
            </div>

            {lastUpdate && (
                <p className="text-xs text-gray-500 mb-3">Last updated: {lastUpdate}</p>
            )}

            <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3">
                {priceEntries.map(([ticker, quote]) => (
                    <div
                        key={ticker}
                        className="bg-slate-900 rounded-lg p-3 border border-slate-700 hover:border-blue-500 transition-colors"
                    >
                        <div className="font-mono text-sm text-blue-400 font-bold">
                            {ticker.replace('.NS', '')}
                        </div>
                        <div className="text-lg font-bold text-gray-100 mt-1">
                            {formatPrice(quote.live_price)}
                        </div>
                        <div className={`text-sm flex items-center gap-1 ${getChangeColor(quote.day_change)}`}>
                            <span>{quote.day_change >= 0 ? '▲' : '▼'}</span>
                            <span>{Math.abs(quote.day_change).toFixed(2)}</span>
                            <span>({quote.day_change_pct >= 0 ? '+' : ''}{quote.day_change_pct.toFixed(2)}%)</span>
                        </div>
                        <div className="text-xs text-gray-500 mt-1">
                            H: {quote.day_high.toFixed(2)} L: {quote.day_low.toFixed(2)}
                        </div>
                    </div>
                ))}
            </div>
        </div>
    );
}

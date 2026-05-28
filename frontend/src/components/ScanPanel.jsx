import React, { useState } from 'react';

const API_BASE = "http://localhost:8000/api";

export default function ScanPanel({ onScanComplete }) {
    const [loading, setLoading] = useState(false);
    const [lastScan, setLastScan] = useState(null);
    const [error, setError] = useState(null);

    const handleScan = async () => {
        setLoading(true);
        setError(null);
        try {
            const res = await fetch(`${API_BASE}/scan`, { method: 'POST' });
            const data = await res.json();
            setLastScan(new Date().toLocaleTimeString());
            if (onScanComplete) {
                onScanComplete(data);
            }
        } catch (err) {
            console.error("Scan failed:", err);
            setError("Failed to scan market. Check backend.");
        }
        setLoading(false);
    };

    return (
        <div className="card bg-gradient-to-br from-slate-800 to-slate-900 border border-slate-700">
            <div className="flex justify-between items-center">
                <div>
                    <h2 className="text-xl font-bold text-gray-100 flex items-center gap-2">
                        <span className="text-2xl">🔍</span> AI Market Scanner
                    </h2>
                    <p className="text-gray-400 text-sm mt-1">
                        Analyze all stocks, find best strategies, get recommendations
                    </p>
                </div>
                <button
                    onClick={handleScan}
                    disabled={loading}
                    className="bg-gradient-to-r from-blue-600 to-teal-500 hover:from-blue-700 hover:to-teal-600 text-white px-6 py-3 rounded-lg font-bold text-lg shadow-lg disabled:opacity-50 transition-all duration-300 transform hover:scale-105"
                >
                    {loading ? (
                        <span className="flex items-center gap-2">
                            <svg className="animate-spin h-5 w-5" viewBox="0 0 24 24">
                                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
                            </svg>
                            Scanning...
                        </span>
                    ) : "🚀 Scan Market"}
                </button>
            </div>

            {lastScan && (
                <p className="text-green-400 text-sm mt-3">
                    ✅ Last scan: {lastScan}
                </p>
            )}

            {error && (
                <p className="text-red-400 text-sm mt-3">
                    ❌ {error}
                </p>
            )}
        </div>
    );
}

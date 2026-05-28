import React, { useState, useEffect, useRef, useCallback } from 'react';

const API_BASE = "http://localhost:8000/api";

const CATEGORY_CONFIG = {
    all:        { label: "All Decisions",  icon: "📋", color: "purple" },
    trade:      { label: "Trade Decisions", icon: "📊", color: "blue" },
    ml:         { label: "ML & Training",   icon: "🧠", color: "green" },
    scan:       { label: "Scans & Picks",   icon: "🔍", color: "orange" },
    cognition:  { label: "Cognition",       icon: "🧪", color: "pink" },
    sentiment:  { label: "Sentiment",       icon: "🐟", color: "cyan" },
};

const BORDER_COLORS = {
    trade:     "border-blue-600/50",
    ml:        "border-green-600/50",
    scan:      "border-orange-600/50",
    cognition: "border-pink-600/50",
    sentiment: "border-cyan-600/50",
};

const BG_COLORS = {
    trade:     "bg-blue-900/20",
    ml:        "bg-green-900/20",
    scan:      "border-orange-900/20",
    cognition: "bg-pink-900/20",
    sentiment: "bg-cyan-900/20",
};

export default function DecisionLogPanel() {
    const [entries, setEntries] = useState([]);
    const [total, setTotal] = useState(0);
    const [counts, setCounts] = useState({});
    const [category, setCategory] = useState("all");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);
    const [autoRefresh, setAutoRefresh] = useState(true);
    const [lastUpdated, setLastUpdated] = useState(null);
    const [expanded, setExpanded] = useState({});
    const [limit] = useState(100);
    const intervalRef = useRef(null);

    const fetchLog = useCallback(async (showLoading = true) => {
        if (showLoading) setLoading(true);
        setError(null);
        try {
            const res = await fetch(
                `${API_BASE}/decision-log?category=${category}&limit=${limit}`
            );
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const data = await res.json();
            setEntries(data.entries || []);
            setTotal(data.total || 0);
            setCounts(data.counts || {});
            setLastUpdated(new Date());
        } catch (err) {
            setError(err.message || "Failed to fetch decision log");
        }
        setLoading(false);
    }, [category, limit]);


    // Initial fetch + auto-refresh
    useEffect(() => {
        fetchLog(true);
    }, [fetchLog]);

    useEffect(() => {
        if (intervalRef.current) clearInterval(intervalRef.current);
        if (autoRefresh) {
            intervalRef.current = setInterval(() => fetchLog(false), 30000);
        }
        return () => { if (intervalRef.current) clearInterval(intervalRef.current); };
    }, [autoRefresh, fetchLog]);

    const toggleExpand = (idx) => {
        setExpanded(prev => ({ ...prev, [idx]: !prev[idx] }));
    };

    const categoryKeys = Object.keys(CATEGORY_CONFIG);

    return (
        <div className="bg-gradient-to-br from-indigo-900/40 to-slate-900 border border-indigo-700/50 rounded-xl p-6">
            {/* Header */}
            <div className="flex justify-between items-start mb-6">
                <div>
                    <h2 className="text-2xl font-bold text-gray-100 flex items-center gap-3">
                        🧠 Argus Decision Log
                        <span className="text-xs bg-indigo-700 px-2 py-1 rounded">Live</span>
                    </h2>
                    <p className="text-gray-400 text-sm mt-1">
                        Every decision Argus makes, explained in plain English — trades, ML, scans, cognition, sentiment
                    </p>
                </div>
                <div className="flex items-center gap-3">
                    <label className="flex items-center gap-2 text-xs text-gray-400 cursor-pointer">
                        <input
                            type="checkbox"
                            checked={autoRefresh}
                            onChange={(e) => setAutoRefresh(e.target.checked)}
                            className="rounded"
                        />
                        Auto-refresh (30s)
                    </label>
                    <button
                        onClick={() => fetchLog(true)}
                        disabled={loading}
                        className="bg-indigo-600 hover:bg-indigo-700 text-white px-4 py-2 rounded-lg text-sm disabled:opacity-50"
                    >
                        {loading ? "Loading..." : "🔄 Refresh"}
                    </button>
                </div>
            </div>

            {/* Category Filters */}
            <div className="flex flex-wrap gap-2 mb-6">
                {categoryKeys.map(key => {
                    const cfg = CATEGORY_CONFIG[key];
                    const count = key === "all" ? total : (counts[key] || 0);
                    const isActive = category === key;
                    return (
                        <button
                            key={key}
                            onClick={() => setCategory(key)}
                            className={`px-4 py-2 rounded-lg text-sm font-medium transition-all flex items-center gap-2 ${
                                isActive
                                    ? 'bg-indigo-600 text-white shadow-lg'
                                    : 'bg-slate-800 text-gray-400 hover:bg-slate-700 hover:text-gray-200'
                            }`}
                        >
                            <span>{cfg.icon}</span>
                            <span>{cfg.label}</span>
                            <span className={`text-xs px-1.5 py-0.5 rounded-full ${
                                isActive ? 'bg-indigo-500' : 'bg-slate-700'
                            }`}>{count}</span>
                        </button>
                    );
                })}
            </div>

            {/* Stats Bar */}
            <div className="flex gap-4 mb-6 text-xs text-gray-500 bg-slate-900/50 rounded-lg p-3">
                <span>📊 {total} total decisions</span>
                <span>|</span>
                <span>📈 {counts.trade || 0} trades</span>
                <span>🧠 {counts.ml || 0} ML</span>
                <span>🔍 {counts.scan || 0} scans</span>
                <span>🧪 {counts.cognition || 0} cognition</span>
                <span>🐟 {counts.sentiment || 0} sentiment</span>
                {lastUpdated && (
                    <>
                        <span>|</span>
                        <span>Updated: {lastUpdated.toLocaleTimeString()}</span>
                    </>
                )}
            </div>

            {error && (
                <div className="mb-4 bg-red-900/30 border border-red-700 rounded-lg p-4 text-red-300 text-sm">
                    {error}
                </div>
            )}


            {/* Decision Feed */}
            <div className="space-y-3 max-h-[70vh] overflow-y-auto pr-2">
                {entries.length === 0 && !loading && (
                    <div className="text-center py-16 text-gray-500">
                        <p className="text-5xl mb-4">🧠</p>
                        <p className="text-lg font-bold">No decisions yet</p>
                        <p className="text-sm mt-2">
                            Argus will log decisions here as it scans, trades, and learns.
                            Run a scan or wait for the next 5-minute cycle.
                        </p>
                    </div>
                )}

                {entries.map((entry, idx) => {
                    const borderColor = BORDER_COLORS[entry.category] || "border-slate-600/50";
                    const isOpen = expanded[idx];
                    return (
                        <div
                            key={idx}
                            className={`border-l-4 ${borderColor} bg-slate-800/60 rounded-r-lg p-4 hover:bg-slate-800/80 transition-all cursor-pointer`}
                            onClick={() => toggleExpand(idx)}
                        >
                            <div className="flex justify-between items-start">
                                <div className="flex-1">
                                    <div className="flex items-center gap-2 mb-1">
                                        <span className="text-lg">{entry.icon}</span>
                                        <span className="font-semibold text-gray-200 text-sm">
                                            {entry.title}
                                        </span>
                                        <span className={`text-xs px-2 py-0.5 rounded-full ${
                                            entry.category === 'trade' ? 'bg-blue-900/50 text-blue-300' :
                                            entry.category === 'ml' ? 'bg-green-900/50 text-green-300' :
                                            entry.category === 'scan' ? 'bg-orange-900/50 text-orange-300' :
                                            entry.category === 'cognition' ? 'bg-pink-900/50 text-pink-300' :
                                            entry.category === 'sentiment' ? 'bg-cyan-900/50 text-cyan-300' :
                                            'bg-slate-700 text-gray-400'
                                        }`}>
                                            {CATEGORY_CONFIG[entry.category]?.label || entry.category}
                                        </span>
                                    </div>
                                    <p className="text-gray-400 text-sm leading-relaxed">
                                        {entry.description}
                                    </p>
                                </div>
                                <div className="text-right ml-4 shrink-0">
                                    <p className="text-xs text-gray-500">{entry.ago}</p>
                                    <p className="text-xs text-gray-600 mt-1">
                                        {isOpen ? "▲" : "▼"}
                                    </p>
                                </div>
                            </div>

                            {/* Expanded params */}
                            {isOpen && entry.params && (
                                <div className="mt-3 pt-3 border-t border-slate-700/50">
                                    <p className="text-xs text-gray-500 mb-2 font-semibold">Raw Parameters:</p>
                                    <div className="grid grid-cols-2 md:grid-cols-3 gap-2">
                                        {Object.entries(entry.params).map(([k, v]) => {
                                            if (typeof v === 'object' && v !== null) return null;
                                            return (
                                                <div key={k} className="bg-slate-900/50 rounded p-2">
                                                    <p className="text-xs text-gray-500">{k.replace(/_/g, ' ')}</p>
                                                    <p className="text-xs text-gray-300 font-mono">
                                                        {typeof v === 'number' ? (Number.isInteger(v) ? v : v.toFixed(4)) : String(v)}
                                                    </p>
                                                </div>
                                            );
                                        })}
                                    </div>
                                    {/* Show nested objects */}
                                    {Object.entries(entry.params).map(([k, v]) => {
                                        if (typeof v !== 'object' || v === null || Array.isArray(v)) return null;
                                        return (
                                            <div key={k} className="mt-2">
                                                <p className="text-xs text-gray-500 font-semibold">{k.replace(/_/g, ' ')}:</p>
                                                <div className="grid grid-cols-3 md:grid-cols-4 gap-1 mt-1">
                                                    {Object.entries(v).map(([sk, sv]) => (
                                                        <div key={sk} className="bg-slate-900/50 rounded px-2 py-1">
                                                            <span className="text-xs text-gray-500">{sk}: </span>
                                                            <span className="text-xs text-gray-300 font-mono">
                                                                {typeof sv === 'number' ? sv.toFixed(2) : String(sv)}
                                                            </span>
                                                        </div>
                                                    ))}
                                                </div>
                                            </div>
                                        );
                                    })}
                                    {/* Show arrays */}
                                    {Object.entries(entry.params).map(([k, v]) => {
                                        if (!Array.isArray(v) || v.length === 0) return null;
                                        return (
                                            <div key={k} className="mt-2">
                                                <p className="text-xs text-gray-500 font-semibold">{k.replace(/_/g, ' ')}:</p>
                                                <div className="flex flex-wrap gap-1 mt-1">
                                                    {v.map((item, i) => (
                                                        <span key={i} className="text-xs bg-slate-900/50 rounded px-2 py-1 text-gray-300">
                                                            {typeof item === 'string' ? item : JSON.stringify(item)}
                                                        </span>
                                                    ))}
                                                </div>
                                            </div>
                                        );
                                    })}
                                </div>
                            )}
                        </div>
                    );
                })}
            </div>

            {/* Footer */}
            {entries.length > 0 && (
                <div className="mt-4 text-center text-gray-600 text-xs">
                    Showing {entries.length} of {total} decisions
                    {autoRefresh && " • Auto-refreshing every 30 seconds"}
                </div>
            )}
        </div>
    );
}

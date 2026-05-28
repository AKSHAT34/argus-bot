import React from 'react';

export default function SignalFeed({ signals }) {
    if (!signals || signals.length === 0) return <div className="card">No Active Signals</div>;

    return (
        <div className="card">
            <h2 className="text-xl font-bold mb-4 text-gray-300">Active Signals</h2>
            <div className="space-y-3">
                {signals.map((sig, idx) => (
                    <div key={idx} className="p-3 bg-slate-700 rounded-lg flex justify-between items-center border border-slate-600">
                        <div>
                            <h3 className="font-bold text-lg">{sig.ticker}</h3>
                            <p className="text-xs text-gray-400">{sig.strategy}</p>
                        </div>
                        <div className="text-right">
                            <span className={`px-2 py-1 rounded text-xs font-bold ${sig.signal === "BUY" ? "bg-green-900 text-green-300" : "bg-red-900 text-red-300"}`}>
                                {sig.signal}
                            </span>
                            <p className="text-xs text-gray-400 mt-1">Conv: {(sig.conviction * 100).toFixed(0)}%</p>
                        </div>
                    </div>
                ))}
            </div>
        </div>
    );
}

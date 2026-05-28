import React from 'react';

export default function MarketCard({ data }) {
    if (!data) return <div className="card">Loading Market Data...</div>;

    const getStatusColor = (status) => {
        if (status.includes("Bull")) return "text-green-400";
        if (status.includes("Bear")) return "text-red-400";
        return "text-yellow-400";
    };

    return (
        <div className="card">
            <h2 className="text-xl font-bold mb-4 text-gray-300">Market Regime</h2>
            <div className="flex flex-col gap-2">
                <div className="text-3xl font-bold">
                    <span className={getStatusColor(data.regime)}>{data.regime || "Unknown"}</span>
                </div>
                <div className="grid grid-cols-2 gap-4 mt-4 text-sm">
                    <div>
                        <p className="text-gray-400">NIFTY 50</p>
                        <p className="font-mono">{data.market_data?.NIFTY_price}</p>
                    </div>
                    <div>
                        <p className="text-gray-400">INDIA VIX</p>
                        <p className="font-mono">{data.market_data?.INDIA_VIX}</p>
                    </div>
                    <div>
                        <p className="text-gray-400">Trend</p>
                        <p className="font-mono">{data.trend}</p>
                    </div>
                    <div>
                        <p className="text-gray-400">Volatility</p>
                        <p className="font-mono">{data.volatility}</p>
                    </div>
                </div>
            </div>
        </div>
    );
}

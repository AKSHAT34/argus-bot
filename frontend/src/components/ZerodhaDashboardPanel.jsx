import { useState, useEffect } from 'react';

const ZerodhaDashboardPanel = () => {
    const [status, setStatus] = useState({ connected: false });
    const [holdings, setHoldings] = useState(null);
    const [positions, setPositions] = useState(null);
    const [margins, setMargins] = useState(null);
    const [profile, setProfile] = useState(null);
    const [loading, setLoading] = useState(false);

    // Trading Order State
    const [orders, setOrders] = useState({ orders: [] });
    const [showOrderModal, setShowOrderModal] = useState(false);
    const [orderForm, setOrderForm] = useState({
        order_id: null,
        tradingsymbol: "",
        transaction_type: "BUY",
        quantity: 1,
        exchange: "NSE",
        order_type: "MARKET",
        product: "CNC",
        price: 0,
        trigger_price: 0,
        is_modification: false,
        // SL/TP fields
        enable_sl_tp: false,
        stoploss_price: 0,
        target_price: 0,
        last_price: 0
    });

    // GTT State
    const [gtts, setGtts] = useState({ gtts: [] });
    const [showGttModal, setShowGttModal] = useState(false);
    const [gttForm, setGttForm] = useState({
        tradingsymbol: "",
        exchange: "NSE",
        quantity: 1,
        last_price: 0,
        stoploss_price: 0,
        target_price: 0,
        product: "CNC"
    });

    // Toast State
    const [toast, setToast] = useState({ show: false, message: '', type: 'success' });

    const API_BASE = "http://localhost:8000/api";

    useEffect(() => {
        checkStatus();
        const params = new URLSearchParams(window.location.search);
        const requestToken = params.get('request_token');
        if (requestToken && params.get('status') === 'success') {
            authenticate(requestToken);
        }
    }, []);

    const showToast = (message, type = 'success') => {
        setToast({ show: true, message, type });
        setTimeout(() => setToast({ show: false, message: '', type: 'success' }), 4000);
    };

    const checkStatus = async () => {
        try {
            const res = await fetch(`${API_BASE}/zerodha/status`);
            const data = await res.json();
            setStatus(data);
            if (data.connected) {
                fetchData();
            }
        } catch (err) {
            console.error("Failed to check status", err);
        }
    };

    const authenticate = async (token) => {
        try {
            setLoading(true);
            const res = await fetch(`${API_BASE}/zerodha/auth?request_token=${token}`, {
                method: 'POST'
            });
            const data = await res.json();
            if (data.status === 'success') {
                setStatus({ connected: true });
                fetchData();
                window.history.replaceState({}, document.title, "/");
            }
        } catch (err) {
            console.error("Auth failed", err);
        } finally {
            setLoading(false);
        }
    };

    const fetchData = async () => {
        setLoading(true);
        try {
            const responses = await Promise.all([
                fetch(`${API_BASE}/zerodha/holdings`),
                fetch(`${API_BASE}/zerodha/positions`),
                fetch(`${API_BASE}/zerodha/margins`),
                fetch(`${API_BASE}/zerodha/profile`),
                fetch(`${API_BASE}/zerodha/orders`),
                fetch(`${API_BASE}/zerodha/gtt`)
            ]);

            for (const res of responses) {
                if (res.status === 401) {
                    setStatus({ connected: false });
                    showToast("Session expired. Please login again.", "error");
                    return;
                }
            }

            setHoldings(await responses[0].json());
            setPositions(await responses[1].json());
            setMargins(await responses[2].json());
            setProfile(await responses[3].json());
            setOrders(await responses[4].json());
            setGtts(await responses[5].json());
        } catch (err) {
            console.error("Failed to fetch Zerodha data", err);
            showToast("Failed to fetch data", "error");
        } finally {
            setLoading(false);
        }
    };

    const handleLogin = async () => {
        try {
            const res = await fetch(`${API_BASE}/zerodha/login-url`);
            const data = await res.json();
            if (data.url) {
                window.location.href = data.url;
            }
        } catch (err) {
            console.error("Failed to get login URL", err);
            showToast("Failed to initiate login", "error");
        }
    };

    const openOrderModal = (order = null) => {
        if (order) {
            setOrderForm({
                order_id: order.order_id,
                tradingsymbol: order.tradingsymbol,
                transaction_type: order.transaction_type,
                quantity: order.quantity - order.filled_quantity,
                exchange: order.exchange,
                order_type: order.order_type,
                product: order.product,
                price: order.price,
                trigger_price: order.trigger_price || 0,
                is_modification: true,
                enable_sl_tp: false,
                stoploss_price: 0,
                target_price: 0,
                last_price: 0
            });
        } else {
            setOrderForm({
                order_id: null,
                tradingsymbol: "",
                transaction_type: "BUY",
                quantity: 1,
                exchange: "NSE",
                order_type: "MARKET",
                product: "CNC",
                price: 0,
                trigger_price: 0,
                is_modification: false,
                enable_sl_tp: false,
                stoploss_price: 0,
                target_price: 0,
                last_price: 0
            });
        }
        setShowOrderModal(true);
    };

    const handleOrderSubmit = async () => {
        if (orderForm.is_modification) {
            await handleModifyOrder();
        } else {
            await handlePlaceOrder();
        }
    };

    const handlePlaceOrder = async () => {
        try {
            const res = await fetch(`${API_BASE}/zerodha/orders/place`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(orderForm)
            });

            if (res.status === 401) {
                setStatus({ connected: false });
                showToast("Session expired. Please login again.", "error");
                return;
            }

            const data = await res.json();
            if (data.status === 'success') {
                showToast(`Order Placed! ID: ${data.order_id}`, 'success');
                setShowOrderModal(false);

                // If SL/TP enabled, place GTT OCO order
                if (orderForm.enable_sl_tp && orderForm.transaction_type === 'BUY') {
                    await placeGttAfterOrder();
                }

                fetchData();
            } else {
                showToast(`Error: ${data.error || 'Unknown error'}`, 'error');
            }
        } catch (err) {
            showToast(`Failed to place order: ${err.message}`, 'error');
        }
    };

    const placeGttAfterOrder = async () => {
        try {
            const res = await fetch(`${API_BASE}/zerodha/gtt/place`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    tradingsymbol: orderForm.tradingsymbol,
                    exchange: orderForm.exchange,
                    quantity: orderForm.quantity,
                    last_price: orderForm.last_price || orderForm.price,
                    stoploss_price: orderForm.stoploss_price,
                    target_price: orderForm.target_price,
                    product: orderForm.product
                })
            });
            const data = await res.json();
            if (data.status === 'success') {
                showToast(`GTT SL/Target set! ID: ${data.gtt_id}`, 'success');
            } else {
                showToast(`GTT Error: ${data.error}`, 'error');
            }
        } catch (err) {
            showToast(`GTT Failed: ${err.message}`, 'error');
        }
    };

    const handleModifyOrder = async () => {
        try {
            const res = await fetch(`${API_BASE}/zerodha/orders/${orderForm.order_id}`, {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    quantity: orderForm.quantity,
                    price: orderForm.price,
                    trigger_price: orderForm.trigger_price,
                    order_type: orderForm.order_type
                })
            });

            if (res.status === 401) {
                setStatus({ connected: false });
                showToast("Session expired. Please login again.", "error");
                return;
            }

            const data = await res.json();
            if (data.status === 'success') {
                showToast(`Order Modified! ID: ${data.result.order_id}`, 'success');
                setShowOrderModal(false);
                fetchData();
            } else {
                showToast(`Error: ${data.error || 'Unknown error'}`, 'error');
            }
        } catch (err) {
            showToast(`Failed to modify order: ${err.message}`, 'error');
        }
    };

    const cancelOrder = async (orderId) => {
        if (!confirm("Are you sure you want to cancel this order?")) return;
        try {
            const res = await fetch(`${API_BASE}/zerodha/orders/${orderId}`, { method: 'DELETE' });
            const data = await res.json();
            if (data.status === 'success') {
                showToast("Order cancelled successfully", 'success');
                fetchData();
            } else {
                showToast(`Error: ${data.error}`, 'error');
            }
        } catch (err) {
            showToast("Failed to cancel order", 'error');
        }
    };

    // GTT Functions
    const openGttModal = (holding = null) => {
        if (holding) {
            setGttForm({
                tradingsymbol: holding.symbol || holding.tradingsymbol,
                exchange: holding.exchange || "NSE",
                quantity: holding.quantity,
                last_price: holding.last_price || holding.ltp || 0,
                stoploss_price: Math.round((holding.last_price || 0) * 0.95), // Default 5% SL
                target_price: Math.round((holding.last_price || 0) * 1.20),  // Default 20% Target
                product: "CNC"
            });
        } else {
            setGttForm({
                tradingsymbol: "",
                exchange: "NSE",
                quantity: 1,
                last_price: 0,
                stoploss_price: 0,
                target_price: 0,
                product: "CNC"
            });
        }
        setShowGttModal(true);
    };

    const handlePlaceGtt = async () => {
        try {
            const res = await fetch(`${API_BASE}/zerodha/gtt/place`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(gttForm)
            });

            if (res.status === 401) {
                setStatus({ connected: false });
                showToast("Session expired.", "error");
                return;
            }

            const data = await res.json();
            if (data.status === 'success') {
                showToast(`GTT SL/Target Set! ID: ${data.gtt_id}`, 'success');
                setShowGttModal(false);
                fetchData();
            } else {
                showToast(`Error: ${data.error}`, 'error');
            }
        } catch (err) {
            showToast(`Failed: ${err.message}`, 'error');
        }
    };

    const cancelGtt = async (triggerId) => {
        if (!confirm("Cancel this GTT (SL/Target)?")) return;
        try {
            const res = await fetch(`${API_BASE}/zerodha/gtt/${triggerId}`, { method: 'DELETE' });
            const data = await res.json();
            if (data.status === 'success') {
                showToast("GTT cancelled", 'success');
                fetchData();
            } else {
                showToast(`Error: ${data.error}`, 'error');
            }
        } catch (err) {
            showToast("Failed to cancel GTT", 'error');
        }
    };

    const formatPrice = (price) => {
        return new Intl.NumberFormat('en-IN', {
            style: 'currency',
            currency: 'INR',
            maximumFractionDigits: 2
        }).format(price);
    };

    // Login Screen
    if (!status.connected) {
        return (
            <div className="bg-slate-800 rounded-xl p-8 border border-slate-700 text-center relative">
                {toast.show && (
                    <div className={`fixed top-24 right-8 z-[100] px-6 py-4 rounded-lg shadow-2xl flex items-center gap-3 border border-white/10 ${toast.type === 'success' ? 'bg-green-600' : 'bg-red-600'} text-white`}>
                        <span className="text-xl">{toast.type === 'success' ? '✅' : '⚠️'}</span>
                        <div>
                            <p className="font-bold">{toast.type === 'success' ? 'Success' : 'Error'}</p>
                            <p className="text-sm opacity-90">{toast.message}</p>
                        </div>
                    </div>
                )}
                <div className="mb-6">
                    <img src="https://zerodha.com/static/images/logo.svg" alt="Zerodha" className="h-12 mx-auto filter invert brightness-200" />
                </div>
                <h2 className="text-2xl font-bold text-white mb-4">Connect to Zerodha Kite</h2>
                <p className="text-gray-400 mb-8 max-w-md mx-auto">Link your Zerodha account to sync your portfolio and execute trades.</p>
                <button onClick={handleLogin} className="bg-orange-600 hover:bg-orange-700 text-white font-bold py-3 px-8 rounded-lg flex items-center gap-2 mx-auto">
                    🔑 Login with Kite
                </button>
            </div>
        );
    }

    if (loading && !holdings) {
        return <div className="text-center py-20 text-gray-400">Loading Zerodha Portfolio...</div>;
    }

    return (
        <div className="space-y-6 relative">
            {/* Toast */}
            {toast.show && (
                <div className={`fixed top-24 right-8 z-[100] px-6 py-4 rounded-lg shadow-2xl flex items-center gap-3 border border-white/10 ${toast.type === 'success' ? 'bg-green-600' : 'bg-red-600'} text-white`}>
                    <span className="text-xl">{toast.type === 'success' ? '✅' : '⚠️'}</span>
                    <div>
                        <p className="font-bold">{toast.type === 'success' ? 'Success' : 'Error'}</p>
                        <p className="text-sm opacity-90">{toast.message}</p>
                    </div>
                    <button onClick={() => setToast({ ...toast, show: false })} className="ml-4 hover:bg-white/20 rounded-full p-1">✕</button>
                </div>
            )}

            {/* Header Stats */}
            <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
                <div className="bg-slate-800 rounded-lg p-4 border border-slate-700">
                    <p className="text-xs text-gray-400">Account</p>
                    <p className="text-lg font-bold text-white flex items-center gap-2">
                        {profile?.user_name}
                        <span className="text-xs bg-orange-900 text-orange-200 px-2 py-0.5 rounded">{profile?.user_id}</span>
                    </p>
                </div>
                <div className="bg-slate-800 rounded-lg p-4 border border-slate-700">
                    <p className="text-xs text-gray-400">Available Funds</p>
                    <p className="text-xl font-bold text-green-400">{formatPrice(margins?.equity?.available?.cash || 0)}</p>
                </div>
                <div className="bg-slate-800 rounded-lg p-4 border border-slate-700">
                    <p className="text-xs text-gray-400">Holdings Value</p>
                    <p className="text-xl font-bold text-blue-400">{formatPrice(holdings?.total_current || 0)}</p>
                </div>
                <div className="bg-slate-800 rounded-lg p-4 border border-slate-700">
                    <p className="text-xs text-gray-400">Total P&L</p>
                    <p className={`text-xl font-bold ${holdings?.total_pnl >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                        {holdings?.total_pnl >= 0 ? '+' : ''}{formatPrice(holdings?.total_pnl || 0)}
                        <span className="text-sm ml-2 opacity-75">({holdings?.total_pnl_pct}%)</span>
                    </p>
                </div>
            </div>

            {/* Actions */}
            <div className="flex justify-end gap-3">
                <button onClick={fetchData} className="bg-slate-700 hover:bg-slate-600 text-white py-2 px-4 rounded flex items-center gap-2">
                    🔄 Refresh
                </button>
                <button onClick={() => openOrderModal(null)} className="bg-blue-600 hover:bg-blue-700 text-white font-bold py-2 px-6 rounded shadow-lg flex items-center gap-2">
                    ➕ New Order
                </button>
            </div>

            {/* Order Book */}
            {orders?.orders?.length > 0 && (
                <div className="bg-slate-800 rounded-xl border border-slate-700 overflow-hidden">
                    <div className="p-4 border-b border-slate-700"><h3 className="font-bold text-lg">📜 Order Book</h3></div>
                    <div className="overflow-x-auto max-h-60 overflow-y-auto">
                        <table className="w-full text-sm text-left">
                            <thead className="bg-slate-900 text-gray-400 uppercase text-xs sticky top-0">
                                <tr>
                                    <th className="px-4 py-3">Time</th>
                                    <th className="px-4 py-3">Type</th>
                                    <th className="px-4 py-3">Instrument</th>
                                    <th className="px-4 py-3 text-right">Qty</th>
                                    <th className="px-4 py-3">Status</th>
                                    <th className="px-4 py-3 text-right">Price</th>
                                    <th className="px-4 py-3 text-right">Actions</th>
                                </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-700">
                                {orders.orders.map((o, i) => (
                                    <tr key={i} className="hover:bg-slate-700/50">
                                        <td className="px-4 py-3 text-gray-400">{new Date(o.order_timestamp).toLocaleTimeString()}</td>
                                        <td className={`px-4 py-3 font-bold ${o.transaction_type === 'BUY' ? 'text-green-400' : 'text-red-400'}`}>{o.transaction_type}</td>
                                        <td className="px-4 py-3 font-semibold">{o.tradingsymbol}</td>
                                        <td className="px-4 py-3 text-right">{o.filled_quantity}/{o.quantity}</td>
                                        <td className="px-4 py-3">
                                            <span className={`px-2 py-0.5 rounded text-xs ${o.status === 'COMPLETE' ? 'bg-green-900 text-green-200' : o.status === 'REJECTED' ? 'bg-red-900 text-red-200' : 'bg-yellow-900 text-yellow-200'}`}>{o.status}</span>
                                        </td>
                                        <td className="px-4 py-3 text-right">{o.average_price || o.price}</td>
                                        <td className="px-4 py-3 text-right flex gap-2 justify-end">
                                            {o.status === 'OPEN' && (
                                                <>
                                                    <button onClick={() => openOrderModal(o)} className="text-xs text-blue-400 hover:underline">Modify</button>
                                                    <button onClick={() => cancelOrder(o.order_id)} className="text-xs text-red-400 hover:underline">Cancel</button>
                                                </>
                                            )}
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                </div>
            )}

            {/* GTT Orders (SL/Target) */}
            {gtts?.gtts?.length > 0 && (
                <div className="bg-slate-800 rounded-xl border border-slate-700 overflow-hidden">
                    <div className="p-4 border-b border-slate-700"><h3 className="font-bold text-lg">🎯 Active SL/Target (GTT)</h3></div>
                    <div className="overflow-x-auto max-h-48 overflow-y-auto">
                        <table className="w-full text-sm text-left">
                            <thead className="bg-slate-900 text-gray-400 uppercase text-xs sticky top-0">
                                <tr>
                                    <th className="px-4 py-3">Instrument</th>
                                    <th className="px-4 py-3 text-right">Qty</th>
                                    <th className="px-4 py-3 text-right">Stop Loss</th>
                                    <th className="px-4 py-3 text-right">Target</th>
                                    <th className="px-4 py-3">Status</th>
                                    <th className="px-4 py-3 text-right">Action</th>
                                </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-700">
                                {gtts.gtts.map((g, i) => (
                                    <tr key={i} className="hover:bg-slate-700/50">
                                        <td className="px-4 py-3 font-semibold">{g.condition?.tradingsymbol}</td>
                                        <td className="px-4 py-3 text-right">{g.orders?.[0]?.quantity || '-'}</td>
                                        <td className="px-4 py-3 text-right text-red-400">{g.condition?.trigger_values?.[0]}</td>
                                        <td className="px-4 py-3 text-right text-green-400">{g.condition?.trigger_values?.[1]}</td>
                                        <td className="px-4 py-3">
                                            <span className={`px-2 py-0.5 rounded text-xs ${g.status === 'active' ? 'bg-blue-900 text-blue-200' : 'bg-gray-700 text-gray-300'}`}>{g.status}</span>
                                        </td>
                                        <td className="px-4 py-3 text-right">
                                            <button onClick={() => cancelGtt(g.id)} className="text-xs text-red-400 hover:underline">Cancel</button>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                </div>
            )}

            {/* Holdings */}
            <div className="bg-slate-800 rounded-xl border border-slate-700 overflow-hidden">
                <div className="p-4 border-b border-slate-700"><h3 className="font-bold text-lg">💼 Portfolio Holdings</h3></div>
                {holdings?.holdings?.length > 0 ? (
                    <div className="overflow-x-auto">
                        <table className="w-full text-sm text-left">
                            <thead className="bg-slate-900 text-gray-400 uppercase text-xs">
                                <tr>
                                    <th className="px-4 py-3">Instrument</th>
                                    <th className="px-4 py-3 text-right">Qty</th>
                                    <th className="px-4 py-3 text-right">Avg</th>
                                    <th className="px-4 py-3 text-right">LTP</th>
                                    <th className="px-4 py-3 text-right">P&L</th>
                                    <th className="px-4 py-3 text-right">Actions</th>
                                </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-700">
                                {holdings.holdings.map((h, i) => (
                                    <tr key={i} className="hover:bg-slate-700/50">
                                        <td className="px-4 py-3">
                                            <span className="font-bold text-blue-400">{h.symbol}</span>
                                            <span className="text-xs text-gray-500 ml-1">{h.exchange}</span>
                                        </td>
                                        <td className="px-4 py-3 text-right">{h.quantity}</td>
                                        <td className="px-4 py-3 text-right">{formatPrice(h.avg_price)}</td>
                                        <td className="px-4 py-3 text-right font-mono">{formatPrice(h.last_price)}</td>
                                        <td className={`px-4 py-3 text-right font-bold ${h.pnl >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                                            {h.pnl >= 0 ? '+' : ''}{formatPrice(h.pnl)} <span className="text-xs">({h.pnl_pct}%)</span>
                                        </td>
                                        <td className="px-4 py-3 text-right">
                                            <button onClick={() => openGttModal(h)} className="text-xs bg-purple-600 hover:bg-purple-700 text-white px-2 py-1 rounded">
                                                🎯 Set SL/Target
                                            </button>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                ) : (
                    <div className="p-8 text-center text-gray-400">No holdings found.</div>
                )}
            </div>

            {/* Order Modal */}
            {showOrderModal && (
                <div className="fixed inset-0 bg-black/70 flex items-center justify-center p-4 z-50">
                    <div className="bg-slate-800 rounded-xl border border-slate-700 p-6 max-w-md w-full shadow-2xl max-h-[90vh] overflow-y-auto">
                        <h3 className="text-xl font-bold mb-4">{orderForm.is_modification ? 'Modify Order' : 'Place Order'}</h3>
                        <div className="space-y-4">
                            <div>
                                <label className="block text-xs text-gray-400 mb-1">Symbol</label>
                                <input type="text" className="w-full bg-slate-900 border border-slate-600 rounded p-2 text-white uppercase disabled:opacity-50" placeholder="e.g. INFY" value={orderForm.tradingsymbol} onChange={e => setOrderForm({ ...orderForm, tradingsymbol: e.target.value.toUpperCase() })} disabled={orderForm.is_modification} />
                            </div>
                            <div className="grid grid-cols-2 gap-4">
                                <div>
                                    <label className="block text-xs text-gray-400 mb-1">Action</label>
                                    <select className="w-full bg-slate-900 border border-slate-600 rounded p-2 text-white disabled:opacity-50" value={orderForm.transaction_type} onChange={e => setOrderForm({ ...orderForm, transaction_type: e.target.value })} disabled={orderForm.is_modification}>
                                        <option value="BUY">BUY</option>
                                        <option value="SELL">SELL</option>
                                    </select>
                                </div>
                                <div>
                                    <label className="block text-xs text-gray-400 mb-1">Quantity</label>
                                    <input type="number" className="w-full bg-slate-900 border border-slate-600 rounded p-2 text-white" value={orderForm.quantity} onChange={e => setOrderForm({ ...orderForm, quantity: parseInt(e.target.value) })} />
                                </div>
                            </div>
                            <div className="grid grid-cols-2 gap-4">
                                <div>
                                    <label className="block text-xs text-gray-400 mb-1">Order Type</label>
                                    <select className="w-full bg-slate-900 border border-slate-600 rounded p-2 text-white" value={orderForm.order_type} onChange={e => setOrderForm({ ...orderForm, order_type: e.target.value })}>
                                        <option value="MARKET">MARKET</option>
                                        <option value="LIMIT">LIMIT</option>
                                    </select>
                                </div>
                                <div>
                                    <label className="block text-xs text-gray-400 mb-1">Product</label>
                                    <select className="w-full bg-slate-900 border border-slate-600 rounded p-2 text-white disabled:opacity-50" value={orderForm.product} onChange={e => setOrderForm({ ...orderForm, product: e.target.value })} disabled={orderForm.is_modification}>
                                        <option value="CNC">CNC (Delivery)</option>
                                        <option value="MIS">MIS (Intraday)</option>
                                    </select>
                                </div>
                            </div>
                            {orderForm.order_type === 'LIMIT' && (
                                <div>
                                    <label className="block text-xs text-gray-400 mb-1">Limit Price</label>
                                    <input type="number" className="w-full bg-slate-900 border border-slate-600 rounded p-2 text-white" value={orderForm.price} onChange={e => setOrderForm({ ...orderForm, price: parseFloat(e.target.value), last_price: parseFloat(e.target.value) })} />
                                </div>
                            )}

                            {/* SL/TP Toggle - Only for BUY orders */}
                            {!orderForm.is_modification && orderForm.transaction_type === 'BUY' && (
                                <div className="border-t border-slate-700 pt-4 mt-4">
                                    <label className="flex items-center gap-3 cursor-pointer">
                                        <input type="checkbox" checked={orderForm.enable_sl_tp} onChange={e => setOrderForm({ ...orderForm, enable_sl_tp: e.target.checked })} className="w-5 h-5 accent-purple-600" />
                                        <span className="text-white font-medium">🎯 Set Stop Loss & Target</span>
                                    </label>
                                    {orderForm.enable_sl_tp && (
                                        <div className="grid grid-cols-2 gap-4 mt-3">
                                            <div>
                                                <label className="block text-xs text-red-400 mb-1">Stop Loss Price</label>
                                                <input type="number" className="w-full bg-slate-900 border border-red-600/50 rounded p-2 text-white" value={orderForm.stoploss_price} onChange={e => setOrderForm({ ...orderForm, stoploss_price: parseFloat(e.target.value) })} />
                                            </div>
                                            <div>
                                                <label className="block text-xs text-green-400 mb-1">Target Price</label>
                                                <input type="number" className="w-full bg-slate-900 border border-green-600/50 rounded p-2 text-white" value={orderForm.target_price} onChange={e => setOrderForm({ ...orderForm, target_price: parseFloat(e.target.value) })} />
                                            </div>
                                        </div>
                                    )}
                                </div>
                            )}

                            <div className="flex gap-3 mt-6">
                                <button onClick={() => setShowOrderModal(false)} className="flex-1 bg-slate-700 hover:bg-slate-600 text-white py-2 rounded">Cancel</button>
                                <button onClick={handleOrderSubmit} className={`flex-1 font-bold py-2 rounded text-white ${orderForm.transaction_type === 'BUY' ? 'bg-blue-600 hover:bg-blue-700' : 'bg-orange-600 hover:bg-orange-700'}`}>
                                    {orderForm.is_modification ? 'Modify' : orderForm.transaction_type}
                                </button>
                            </div>
                        </div>
                    </div>
                </div>
            )}

            {/* GTT Modal (For Holdings) */}
            {showGttModal && (
                <div className="fixed inset-0 bg-black/70 flex items-center justify-center p-4 z-50">
                    <div className="bg-slate-800 rounded-xl border border-slate-700 p-6 max-w-md w-full shadow-2xl">
                        <h3 className="text-xl font-bold mb-4">🎯 Set Stop Loss & Target</h3>
                        <div className="space-y-4">
                            <div className="bg-slate-900 rounded p-3 flex justify-between items-center">
                                <span className="text-gray-400">Stock</span>
                                <span className="font-bold text-blue-400">{gttForm.tradingsymbol}</span>
                            </div>
                            <div className="grid grid-cols-2 gap-4">
                                <div className="bg-slate-900 rounded p-3">
                                    <span className="text-xs text-gray-400">Quantity</span>
                                    <p className="font-bold">{gttForm.quantity}</p>
                                </div>
                                <div className="bg-slate-900 rounded p-3">
                                    <span className="text-xs text-gray-400">Current Price</span>
                                    <p className="font-bold">{formatPrice(gttForm.last_price)}</p>
                                </div>
                            </div>
                            <div>
                                <label className="block text-xs text-red-400 mb-1">Stop Loss Price (Sell if falls to)</label>
                                <input type="number" className="w-full bg-slate-900 border border-red-600/50 rounded p-2 text-white" value={gttForm.stoploss_price} onChange={e => setGttForm({ ...gttForm, stoploss_price: parseFloat(e.target.value) })} />
                            </div>
                            <div>
                                <label className="block text-xs text-green-400 mb-1">Target Price (Sell if rises to)</label>
                                <input type="number" className="w-full bg-slate-900 border border-green-600/50 rounded p-2 text-white" value={gttForm.target_price} onChange={e => setGttForm({ ...gttForm, target_price: parseFloat(e.target.value) })} />
                            </div>
                            <div className="flex gap-3 mt-6">
                                <button onClick={() => setShowGttModal(false)} className="flex-1 bg-slate-700 hover:bg-slate-600 text-white py-2 rounded">Cancel</button>
                                <button onClick={handlePlaceGtt} className="flex-1 bg-purple-600 hover:bg-purple-700 font-bold py-2 rounded text-white">
                                    Set SL/Target
                                </button>
                            </div>
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
};

export default ZerodhaDashboardPanel;

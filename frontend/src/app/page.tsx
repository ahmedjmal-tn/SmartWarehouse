"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Camera,
  Truck,
  Package,
  Activity,
  CheckCircle,
  AlertTriangle,
  User,
  LogOut,
  Menu,
  X,
  History,
  MessageSquare,
  Clock,
  Send,
  Loader2,
  XCircle,
  AlertCircle,
} from "lucide-react";
import Link from "next/link";
import { API_BASE } from "../lib/api";
import { clearAuth, getAuth } from "../lib/auth";

// Types
type ChatSession = {
  id: string;
  title: string;
  lastMessage: string;
  timestamp: string;
};

type PlateHistoryEntry = {
  id: string;
  plate: string;
  timestamp: string;
  gate: string;
  action: string;
  status: "success" | "error" | "warning";
};

export default function Dashboard() {
  const [loading, setLoading] = useState(false);
  const [chatLoading, setChatLoading] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [image, setImage] = useState<string | null>(null);
  const [chatInput, setChatInput] = useState("");
  const [chatLog, setChatLog] = useState<
    { role: "user" | "ai"; text: string }[]
  >([]);
  const [showProfileMenu, setShowProfileMenu] = useState(false);
  const [showMobileMenu, setShowMobileMenu] = useState(false);
  const [showHistoryModal, setShowHistoryModal] = useState(false);
  const [plateHistory, setPlateHistory] = useState<PlateHistoryEntry[]>([]);
  const [activeSession, setActiveSession] = useState<string>("session-1");
  
  // Fake sessions for now (as requested)
  const [chatSessions] = useState<ChatSession[]>([
    {
      id: "session-1",
      title: "Session Actuelle",
      lastMessage: "Bonjour, je voudrais passer une commande...",
      timestamp: "Il y a 2 min",
    },
    {
      id: "session-2",
      title: "Consultation Stock",
      lastMessage: "Quel est le stock disponible pour...",
      timestamp: "Hier",
    },
    {
      id: "session-3",
      title: "Historique Commandes",
      lastMessage: "Pouvez-vous me donner l'historique...",
      timestamp: "Il y a 3 jours",
    },
  ]);

  const auth = useMemo(() => getAuth(), []);
  const role = (auth?.role || "").toLowerCase();
  const isManager = role === "gerant";

  useEffect(() => {
    // Simple route-guard on client.
    if (!auth) {
      window.location.href = "/login";
    }
    // Load plate history from localStorage
    const savedHistory = localStorage.getItem("plate_history");
    if (savedHistory) {
      try {
        setPlateHistory(JSON.parse(savedHistory));
      } catch (e) {
        console.error("Error loading history:", e);
      }
    }
  }, [auth]);

  const addToHistory = (entry: PlateHistoryEntry) => {
    const newHistory = [entry, ...plateHistory].slice(0, 50); // Keep last 50
    setPlateHistory(newHistory);
    localStorage.setItem("plate_history", JSON.stringify(newHistory));
  };

  const handleChatSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!chatInput.trim() || chatLoading) return;

    const userMsg = chatInput;
    setChatLog((prev) => [...prev, { role: "user", text: userMsg }]);
    setChatInput("");
    setChatLoading(true);

    try {
      // Automatically get user name from LocalStorage
      const driverName =
        auth?.fullName ||
        (typeof window !== "undefined"
          ? window.localStorage.getItem("sw_driver_name")
          : null);
      
      const res = await fetch(`${API_BASE}/chatbot-order`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: userMsg,
          session_id: auth?.sessionId || "default",
          user_role: auth?.role || null,
          user_name: driverName,
          user_email: auth?.email || null,
        }),
      });
      const data = await res.json();
      setChatLog((prev) => [...prev, { role: "ai", text: data.message }]);
    } catch (err) {
      setChatLog((prev) => [
        ...prev,
        { role: "ai", text: "Erreur de connexion à l'assistant IA." },
      ]);
    } finally {
      setChatLoading(false);
    }
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setImage(URL.createObjectURL(file));
    setLoading(true);

    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await fetch(`${API_BASE}/process-entrance`, {
        method: "POST",
        body: formData,
      });
      const data = await res.json();
      setResult(data);

      // Add to history
      if (data.plate) {
        const historyEntry: PlateHistoryEntry = {
          id: Date.now().toString(),
          plate: data.plate,
          timestamp: new Date().toLocaleString("fr-FR"),
          gate: data.decision?.gate || "N/A",
          action: data.decision?.action || "N/A",
          status: data.status === "success" ? "success" : data.status === "error" ? "error" : "warning",
        };
        addToHistory(historyEntry);
      }
    } catch (err) {
      console.error("Error processing image:", err);
      setResult({
        status: "error",
        message: "Erreur lors du traitement de l'image",
      });
    } finally {
      setLoading(false);
    }
  };

  const handleLogout = () => {
    clearAuth();
    window.location.href = "/login";
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-blue-50 to-indigo-50 text-gray-900 font-sans">
      {/* Navbar */}
      <nav className="bg-white/80 backdrop-blur-xl border-b border-gray-200 shadow-sm sticky top-0 z-50">
        <div className="max-w-[1920px] mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between items-center h-16">
            {/* Logo and Title */}
            <div className="flex items-center gap-3">
              <div className="p-2 bg-gradient-to-br from-blue-600 to-indigo-600 rounded-xl shadow-md">
                <Package className="w-5 h-5 text-white" />
              </div>
              <div>
                <h1 className="text-lg font-bold bg-gradient-to-r from-blue-600 to-indigo-600 bg-clip-text text-transparent">
                  SmartWarehouse AI
                </h1>
                <p className="text-[10px] text-gray-500 font-medium">
                  Autonomous Logistics Intelligence
                </p>
              </div>
            </div>

            {/* Desktop Menu */}
            <div className="hidden md:flex items-center gap-4">
              {/* System Status */}
              <div className="bg-gradient-to-r from-emerald-500 to-teal-500 px-3 py-1.5 rounded-full shadow-sm flex items-center gap-2 text-white">
                <Activity className="w-3.5 h-3.5 animate-pulse" />
                <span className="text-xs font-semibold">Online</span>
              </div>

              {/* History Button */}
              {isManager && (
                <button
                  onClick={() => setShowHistoryModal(true)}
                  className="flex items-center gap-2 bg-white border border-gray-200 rounded-full px-3 py-1.5 hover:shadow-md transition-all text-sm font-medium text-gray-700 hover:border-blue-300"
                >
                  <History className="w-3.5 h-3.5" />
                  Historique
                </button>
              )}

              {/* Profile Menu */}
              <div className="relative">
                <button
                  onClick={() => setShowProfileMenu(!showProfileMenu)}
                  className="flex items-center gap-2 bg-white border border-gray-200 rounded-full pl-3 pr-1.5 py-1.5 hover:shadow-md transition-all"
                >
                  <span className="text-xs font-semibold text-gray-700">
                    {auth?.fullName || "Utilisateur"}
                  </span>
                  <div className="w-7 h-7 bg-gradient-to-br from-blue-600 to-indigo-600 rounded-full flex items-center justify-center">
                    <User className="w-3.5 h-3.5 text-white" />
                  </div>
                </button>

                {/* Dropdown Menu */}
                {showProfileMenu && (
                  <div className="absolute right-0 mt-2 w-48 bg-white rounded-xl shadow-lg border border-gray-200 py-1 z-50">
                    <Link
                      href="/profile"
                      className="flex items-center gap-2 px-3 py-2 hover:bg-gray-50 transition-colors"
                      onClick={() => setShowProfileMenu(false)}
                    >
                      <User className="w-4 h-4 text-gray-600" />
                      <span className="text-sm font-medium text-gray-700">
                        Mon Profil
                      </span>
                    </Link>
                    <div className="border-t border-gray-100 my-1"></div>
                    <button
                      onClick={handleLogout}
                      className="w-full flex items-center gap-2 px-3 py-2 hover:bg-red-50 transition-colors text-left"
                    >
                      <LogOut className="w-4 h-4 text-red-600" />
                      <span className="text-sm font-medium text-red-600">
                        Déconnexion
                      </span>
                    </button>
                  </div>
                )}
              </div>
            </div>

            {/* Mobile Menu Button */}
            <button
              className="md:hidden p-2 rounded-lg bg-white border border-gray-200 hover:bg-gray-50"
              onClick={() => setShowMobileMenu(!showMobileMenu)}
            >
              {showMobileMenu ? (
                <X className="w-5 h-5 text-gray-700" />
              ) : (
                <Menu className="w-5 h-5 text-gray-700" />
              )}
            </button>
          </div>

          {/* Mobile Menu */}
          {showMobileMenu && (
            <div className="md:hidden pb-4 space-y-2">
              <div className="bg-gradient-to-r from-emerald-500 to-teal-500 px-3 py-2 rounded-lg flex items-center gap-2 text-white">
                <Activity className="w-4 h-4 animate-pulse" />
                <span className="text-sm font-semibold">System Online</span>
              </div>
              {isManager && (
                <button
                onClick={() => {
                  setShowHistoryModal(true);
                  setShowMobileMenu(false);
                }}
                className="w-full flex items-center gap-2 bg-white border border-gray-200 rounded-lg px-3 py-2 text-left"
              >
                <History className="w-4 h-4 text-gray-600" />
                <span className="text-sm font-medium text-gray-700">
                  Historique des Entrées
                </span>
                </button>
              )}
              <div className="bg-white rounded-lg border border-gray-200 overflow-hidden">
                <Link
                  href="/profile"
                  className="flex items-center gap-2 px-3 py-2 hover:bg-gray-50 transition-colors"
                  onClick={() => setShowMobileMenu(false)}
                >
                  <User className="w-4 h-4 text-gray-600" />
                  <span className="text-sm font-medium text-gray-700">
                    Mon Profil
                  </span>
                </Link>
                <div className="border-t border-gray-100"></div>
                <button
                  onClick={handleLogout}
                  className="w-full flex items-center gap-2 px-3 py-2 hover:bg-red-50 transition-colors text-left"
                >
                  <LogOut className="w-4 h-4 text-red-600" />
                  <span className="text-sm font-medium text-red-600">
                    Déconnexion
                  </span>
                </button>
              </div>
            </div>
          )}
        </div>
      </nav>

      {/* Main Content - 3 Column Layout */}
      <div className="p-4 lg:p-6">
        <main
          className={`max-w-[1920px] mx-auto grid grid-cols-1 gap-4 lg:gap-6 ${
            isManager ? "lg:grid-cols-12" : ""
          }`}
        >
          
          {/* LEFT COLUMN - Chat Sessions */}
          { (
            <div className="lg:col-span-3 space-y-4">
            <div className="bg-white/80 backdrop-blur-sm rounded-2xl border border-gray-200 shadow-sm p-4">
              <div className="flex items-center gap-2 mb-4">
                <MessageSquare className="w-4 h-4 text-indigo-600" />
                <h2 className="text-sm font-bold text-gray-800">Sessions de Chat</h2>
              </div>
              <div className="space-y-2">
                {chatSessions.map((session) => (
                  <button
                    key={session.id}
                    onClick={() => setActiveSession(session.id)}
                    className={`w-full text-left p-3 rounded-xl transition-all ${
                      activeSession === session.id
                        ? "bg-gradient-to-r from-blue-50 to-indigo-50 border-2 border-blue-200"
                        : "bg-gray-50 border border-gray-200 hover:bg-gray-100"
                    }`}
                  >
                    <div className="flex items-start justify-between mb-1">
                      <h3 className="text-xs font-semibold text-gray-800 truncate">
                        {session.title}
                      </h3>
                      <Clock className="w-3 h-3 text-gray-400 flex-shrink-0" />
                    </div>
                    <p className="text-[10px] text-gray-500 truncate mb-1">
                      {session.lastMessage}
                    </p>
                    <span className="text-[9px] text-gray-400">{session.timestamp}</span>
                  </button>
                ))}
              </div>
              <button className="w-full mt-3 py-2 px-3 bg-gradient-to-r from-blue-600 to-indigo-600 text-white text-xs font-semibold rounded-xl hover:from-blue-700 hover:to-indigo-700 transition-all shadow-sm">
                + Nouvelle Session
              </button>
            </div>

            {/* Quick Stats */}
            <div className="bg-white/80 backdrop-blur-sm rounded-2xl border border-gray-200 shadow-sm p-4">
              <h3 className="text-xs font-bold text-gray-800 mb-3">Statistiques Rapides</h3>
              <div className="space-y-2">
                <div className="flex justify-between items-center">
                  <span className="text-[10px] text-gray-600">Entrées aujourd'hui</span>
                  <span className="text-sm font-bold text-blue-600">{plateHistory.length}</span>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-[10px] text-gray-600">Sessions actives</span>
                  <span className="text-sm font-bold text-emerald-600">3</span>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-[10px] text-gray-600">Système</span>
                  <span className="text-[10px] font-semibold text-emerald-600 flex items-center gap-1">
                    <div className="w-1.5 h-1.5 bg-emerald-500 rounded-full animate-pulse"></div>
                    En ligne
                  </span>
                </div>
              </div>
            </div>
            </div>
          )}

          {/* MIDDLE COLUMN - AI Chatbot Assistant */}
          <div className="lg:col-span-5 space-y-4">
            <div className="bg-white/80 backdrop-blur-sm rounded-2xl border border-gray-200 flex flex-col h-[calc(100vh-180px)] shadow-sm">
              <div className="p-4 border-b border-gray-200 bg-gradient-to-r from-blue-600 to-indigo-600 rounded-t-2xl flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <div className="w-2 h-2 bg-white rounded-full animate-pulse"></div>
                  <span className="text-sm font-bold text-white">
                    Assistant Logistique IA
                  </span>
                </div>
                <span className="text-[10px] text-white/80 font-medium">
                  {auth?.fullName || "Invité"}
                </span>
              </div>
              
              <div className="flex-1 p-4 overflow-y-auto space-y-3 text-xs scrollbar-thin scrollbar-thumb-gray-300 scrollbar-track-transparent">
                {chatLog.length === 0 && (
                  <div className="bg-gradient-to-br from-gray-50 to-blue-50 p-4 rounded-2xl rounded-tl-none max-w-[85%] text-gray-700 border border-gray-200 shadow-sm">
                    {auth?.fullName
                      ? `Bonjour ${auth.fullName}. `
                      : "Bonjour. "}
                    Je suis <span className="font-semibold text-blue-600">SmartWarehouse AI</span>, votre assistant logistique intelligent.
                    <br /><br />
                    💬 Je peux vous aider à :
                    <ul className="mt-2 ml-4 space-y-1 text-[11px]">
                      <li>• Créer ou suivre une commande</li>
                      <li>• Vérifier le stock disponible</li>
                      <li>• Consulter l'historique</li>
                      <li>• Gérer les produits et clients (gérants)</li>
                    </ul>
                  </div>
                )}
                {chatLog.map((msg, i) => (
                  <div
                    key={i}
                    className={`p-3 rounded-2xl max-w-[85%] border shadow-sm animate-fade-in ${
                      msg.role === "user"
                        ? "bg-gradient-to-br from-blue-600 to-indigo-600 border-blue-500/50 ml-auto rounded-tr-none text-white"
                        : "bg-gradient-to-br from-gray-50 to-blue-50 border-gray-200 rounded-tl-none text-gray-700"
                    }`}
                  >
                    {msg.text}
                  </div>
                ))}
                {chatLoading && (
                  <div className="flex items-center gap-2 text-gray-500 animate-pulse">
                    <Loader2 className="w-4 h-4 animate-spin text-blue-600" />
                    <span className="text-xs">L'IA réfléchit...</span>
                  </div>
                )}
              </div>
              
              <div className="p-4 border-t border-gray-200 bg-gray-50/50">
                <form onSubmit={handleChatSubmit} className="relative">
                  <input
                    type="text"
                    value={chatInput}
                    onChange={(e) => setChatInput(e.target.value)}
                    disabled={chatLoading}
                    placeholder="Tapez votre message ici..."
                    className="w-full bg-white border border-gray-300 rounded-xl py-3 pl-4 pr-12 text-xs focus:ring-2 focus:ring-blue-500 focus:border-transparent outline-none transition-all shadow-sm disabled:opacity-50"
                  />
                  <button
                    type="submit"
                    disabled={chatLoading || !chatInput.trim()}
                    className="absolute right-2 top-1/2 -translate-y-1/2 p-2 text-blue-600 hover:text-blue-700 transition-colors hover:scale-110 disabled:opacity-30 disabled:cursor-not-allowed"
                  >
                    {chatLoading ? (
                      <Loader2 className="w-5 h-5 animate-spin" />
                    ) : (
                      <Send className="w-5 h-5" />
                    )}
                  </button>
                </form>
              </div>
            </div>
          </div>

          {/* RIGHT COLUMN - Camera + Agent Decision */}
          {isManager && (
            <div className="lg:col-span-4 space-y-4">
            {/* Camera Feed */}
            <div className="bg-white/80 backdrop-blur-sm rounded-2xl border border-gray-200 overflow-hidden shadow-sm">
              <div className="p-3 border-b border-gray-200 flex justify-between items-center bg-gradient-to-r from-indigo-600 to-blue-600">
                <span className="text-xs font-bold flex items-center gap-2 text-white">
                  <Camera className="w-3.5 h-3.5" />
                  CAMÉRA EN DIRECT - PORTAIL 01
                </span>
                <span className="text-[9px] text-white/80 uppercase tracking-wider font-semibold">
                  ● REC
                </span>
              </div>
              <div className="aspect-video bg-gradient-to-br from-gray-900 to-gray-800 flex items-center justify-center relative">
                {image ? (
                  <img
                    src={image}
                    className="w-full h-full object-cover"
                    alt="Capture"
                  />
                ) : (
                  <div className="text-gray-500 text-center">
                    <Truck className="w-10 h-10 mx-auto mb-2 opacity-40" />
                    <p className="text-[10px] font-medium">En attente d'un véhicule...</p>
                  </div>
                )}
                {loading && (
                  <div className="absolute inset-0 bg-white/95 backdrop-blur-sm flex items-center justify-center">
                    <div className="flex flex-col items-center">
                      <Loader2 className="w-8 h-8 text-blue-600 animate-spin mb-2" />
                      <span className="text-xs font-semibold text-blue-600">
                        Analyse en cours...
                      </span>
                      <span className="text-[10px] text-gray-500 mt-1">
                        OCR + LLM + RAG
                      </span>
                    </div>
                  </div>
                )}
              </div>
              <div className="p-3">
                <label className="block w-full text-center bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 hover:to-indigo-700 text-white font-semibold py-3 rounded-xl transition-all cursor-pointer shadow-sm hover:shadow-md hover:scale-[1.02] text-xs">
                  📸 Simuler une Entrée
                  <input
                    type="file"
                    className="hidden"
                    onChange={handleFileUpload}
                    accept="image/*"
                  />
                </label>
              </div>
            </div>
            {/* Agent Decision Intelligence */}
            {result ? (
              <div
                className={`rounded-2xl border p-6 shadow-sm transition-all ${
                  result.status === "success"
                    ? "bg-white/80 backdrop-blur-sm border-gray-200"
                    : result.status === "error"
                    ? "bg-red-50 border-red-200"
                    : "bg-yellow-50 border-yellow-200"
                }`}
              >
                <div className="flex justify-between items-start mb-4">
                  <div>
                    <div className="flex items-center gap-2 mb-2">
                      <span className={`text-xs font-bold px-3 py-1 rounded-full uppercase shadow-sm ${
                        result.status === "success"
                          ? "bg-gradient-to-r from-emerald-500 to-teal-500 text-white"
                          : result.status === "error"
                          ? "bg-red-500 text-white"
                          : "bg-yellow-500 text-white"
                      }`}>
                        {result.status === "success" ? "✓ Détecté" : result.status === "error" ? "✗ Erreur" : "⚠ Attention"}
                      </span>
                      <span className="text-[10px] text-gray-500 font-medium">
                        {result.timestamp}
                      </span>
                    </div>
                    <h2 className="text-2xl font-bold bg-gradient-to-r from-blue-600 to-indigo-600 bg-clip-text text-transparent">
                      {result.plate || "N/A"}
                    </h2>
                  </div>
                  {result.status === "success" ? (
                    <div className="flex items-center gap-2 px-3 py-1.5 bg-gradient-to-r from-emerald-500 to-teal-500 text-white rounded-full text-[10px] font-bold shadow-sm">
                      <CheckCircle className="w-3.5 h-3.5" />
                      VÉRIFIÉ
                    </div>
                  ) : result.status === "error" ? (
                    <div className="flex items-center gap-2 px-3 py-1.5 bg-red-500 text-white rounded-full text-[10px] font-bold shadow-sm">
                      <XCircle className="w-3.5 h-3.5" />
                      ERREUR
                    </div>
                  ) : (
                    <div className="flex items-center gap-2 px-3 py-1.5 bg-yellow-500 text-white rounded-full text-[10px] font-bold shadow-sm">
                      <AlertCircle className="w-3.5 h-3.5" />
                      ALERTE
                    </div>
                  )}
                </div>

                <div className="prose prose-sm max-w-none">
                  <div className="bg-gradient-to-br from-gray-50 to-blue-50 rounded-xl p-4 border border-gray-200 whitespace-pre-wrap leading-relaxed text-gray-700 text-xs shadow-inner">
                    {result.analysis || result.message || "Aucune analyse disponible."}
                  </div>
                </div>
                
                {result.assistant_message && (
                  <div className="mt-3 rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800 flex items-start gap-2">
                    <CheckCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
                    <span>{result.assistant_message}</span>
                  </div>
                )}

                {result.decision && (
                  <div className="grid grid-cols-2 gap-3 mt-4">
                    <div className="bg-gradient-to-br from-blue-600 to-indigo-600 p-4 rounded-xl shadow-sm">
                      <span className="text-[9px] text-white/80 uppercase font-bold block mb-1">
                        Quai Assigné
                      </span>
                      <span className="text-xl font-mono text-white font-bold">
                        {result.decision.gate || "N/A"}
                      </span>
                    </div>
                    <div className="bg-gradient-to-br from-indigo-600 to-purple-600 p-4 rounded-xl shadow-sm">
                      <span className="text-[9px] text-white/80 uppercase font-bold block mb-1">
                        Action
                      </span>
                      <span className="text-xs font-bold text-white">
                        {result.decision.action || "N/A"}
                      </span>
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <div className="bg-gradient-to-br from-white/80 to-blue-50/50 backdrop-blur-sm rounded-2xl border-2 border-dashed border-gray-300/70 flex flex-col items-center justify-center p-6 text-center shadow-sm hover:border-blue-300/60 transition-all">
                <div className="relative mb-3">
                  <div className="absolute inset-0 bg-blue-500/10 rounded-full blur-xl animate-pulse"></div>
                  <div className="relative p-4 bg-gradient-to-br from-blue-100 to-indigo-100 rounded-xl">
                    <Truck className="w-10 h-10 text-blue-600" />
                  </div>
                </div>
                <h3 className="text-base font-bold text-gray-800 mb-1.5 flex items-center gap-1.5 justify-center">
                  <Camera className="w-4 h-4 text-blue-600" />
                  Aucun véhicule détecté
                </h3>
                <p className="text-gray-600 text-xs max-w-[280px] font-medium leading-relaxed">
                  Capturez ou téléchargez une photo pour lancer l'analyse IA
                </p>
                <div className="flex gap-3 mt-3 text-[10px] text-gray-500">
                  <span className="flex items-center gap-1">
                    <div className="w-1 h-1 bg-emerald-500 rounded-full"></div>
                    YOLO
                  </span>
                  <span className="flex items-center gap-1">
                    <div className="w-1 h-1 bg-blue-500 rounded-full"></div>
                    OCR
                  </span>
                  <span className="flex items-center gap-1">
                    <div className="w-1 h-1 bg-indigo-500 rounded-full"></div>
                    LLM+RAG
                  </span>
                </div>
              </div>
            )}
            </div>
          )}
        </main>
      </div>
      {/* History Modal */}
      {isManager && showHistoryModal && (
        <div className="fixed inset-0 bg-black/50 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl shadow-2xl max-w-4xl w-full max-h-[80vh] overflow-hidden">
            <div className="p-6 border-b border-gray-200 flex justify-between items-center bg-gradient-to-r from-blue-600 to-indigo-600">
              <div className="flex items-center gap-3">
                <History className="w-5 h-5 text-white" />
                <h2 className="text-lg font-bold text-white">
                  Historique des Entrées
                </h2>
              </div>
              <button
                onClick={() => setShowHistoryModal(false)}
                className="p-2 hover:bg-white/20 rounded-lg transition-colors"
              >
                <X className="w-5 h-5 text-white" />
              </button>
            </div>
            <div className="p-6 overflow-y-auto max-h-[calc(80vh-100px)]">
              {plateHistory.length === 0 ? (
                <div className="text-center py-12">
                  <History className="w-16 h-16 text-gray-300 mx-auto mb-4" />
                  <p className="text-gray-500 font-medium">
                    Aucune entrée enregistrée pour le moment.
                  </p>
                </div>
              ) : (
                <div className="space-y-3">
                  {plateHistory.map((entry) => (
                    <div
                      key={entry.id}
                      className={`p-4 rounded-xl border-2 transition-all hover:shadow-md ${
                        entry.status === "success"
                          ? "bg-emerald-50 border-emerald-200"
                          : entry.status === "error"
                          ? "bg-red-50 border-red-200"
                          : "bg-yellow-50 border-yellow-200"
                      }`}
                    >
                      <div className="flex justify-between items-start mb-2">
                        <div className="flex items-center gap-2">
                          {entry.status === "success" ? (
                            <CheckCircle className="w-5 h-5 text-emerald-600" />
                          ) : entry.status === "error" ? (
                            <XCircle className="w-5 h-5 text-red-600" />
                          ) : (
                            <AlertCircle className="w-5 h-5 text-yellow-600" />
                          )}
                          <span className="text-lg font-bold text-gray-800">
                            {entry.plate}
                          </span>
                        </div>
                        <span className="text-xs text-gray-500 font-medium">
                          {entry.timestamp}
                        </span>
                      </div>
                      <div className="grid grid-cols-2 gap-3 text-sm">
                        <div>
                          <span className="text-xs text-gray-500">Quai:</span>
                          <span className="ml-2 font-semibold text-blue-600">
                            {entry.gate}
                          </span>
                        </div>
                        <div>
                          <span className="text-xs text-gray-500">Action:</span>
                          <span className="ml-2 font-semibold text-indigo-600">
                            {entry.action}
                          </span>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function InventoryItem({
  label,
  qty,
  threshold,
  status,
}: {
  label: string;
  qty: number;
  threshold: number;
  status: "critical" | "low" | "healthy";
}) {
  const colors = {
    critical: "bg-gradient-to-r from-red-500 to-pink-500 text-white shadow-lg shadow-red-200",
    low: "bg-gradient-to-r from-amber-500 to-orange-500 text-white shadow-lg shadow-amber-200",
    healthy: "bg-gradient-to-r from-emerald-500 to-teal-500 text-white shadow-lg shadow-emerald-200",
  };

  return (
    <div className="flex justify-between items-center p-4 rounded-2xl bg-gradient-to-br from-gray-50 to-white border border-gray-200 shadow-md hover:shadow-lg transition-all">
      <div>
        <span className="text-sm font-bold text-gray-800">{label}</span>
        <span className="text-[10px] text-gray-500 block font-medium">
          Threshold: {threshold}
        </span>
      </div>
      <div
        className={`px-3 py-1.5 rounded-full text-xs font-bold ${colors[status]}`}
      >
        {qty} Units
      </div>
    </div>
  );
}

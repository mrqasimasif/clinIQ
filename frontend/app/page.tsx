"use client";
import { useState, useRef, useEffect } from "react";
import { Send, Loader2 } from "lucide-react";
import FilterBadges from "@/components/FilterBadges";
import TrialCard from "@/components/TrialCard";

type Message = { role: "user" | "assistant"; content: string };
type Trial = {
  nct_id: string; title: string; phase: string | null;
  status: string | null; conditions: string[]; sponsor: string | null;
  overall_score: number; criteria_breakdown: Record<string, boolean>;
  locations: { city: string; state: string }[] | null;
};

export default function Home() {
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [trials, setTrials] = useState<Trial[]>([]);
  const [filters, setFilters] = useState<Record<string, unknown>>({});
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function send() {
    const msg = input.trim();
    if (!msg || loading) return;
    setInput("");
    setLoading(true);

    setMessages((prev) => [...prev, { role: "user", content: msg }]);

    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: msg, session_id: sessionId }),
    });

    const data = await res.json();
    setSessionId(data.session_id);
    setTrials(data.trials || []);
    setFilters(data.active_filters || {});
    setMessages((prev) => [
      ...prev,
      { role: "assistant", content: data.assistant_message },
    ]);
    setLoading(false);
  }

  return (
    <div className="flex h-screen bg-gray-50 font-sans">

      {/* Left — chat panel */}
      <div className="flex flex-col w-[420px] border-r border-gray-100 bg-white shrink-0">

        {/* Header */}
        <div className="px-5 py-4 border-b border-gray-100">
          <h1 className="text-base font-semibold text-gray-900">ClinIQ</h1>
          <p className="text-xs text-gray-400 mt-0.5">
            Conversational clinical trial search
          </p>
        </div>

        {/* Active filters */}
        <FilterBadges filters={filters} />

        {/* Messages */}
        <div className="flex-1 overflow-y-auto px-4 py-4 space-y-4">
          {messages.length === 0 && (
            <div className="text-center text-gray-300 text-sm mt-16 space-y-3">
              <p className="text-2xl">🔬</p>
              <p>Ask me to find clinical trials.</p>
              <div className="space-y-1 text-xs text-gray-300">
                <p>"Phase 2 lung cancer trials in Kentucky"</p>
                <p>"Diabetes trials for patients over 60"</p>
                <p>"Breast cancer, no prior chemotherapy"</p>
              </div>
            </div>
          )}

          {messages.map((m, i) => (
            <div
              key={i}
              className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}
            >
              <div
                className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed ${
                  m.role === "user"
                    ? "bg-blue-600 text-white rounded-br-sm"
                    : "bg-gray-50 text-gray-800 rounded-bl-sm border border-gray-100"
                }`}
              >
                {m.content}
              </div>
            </div>
          ))}

          {loading && (
            <div className="flex justify-start">
              <div className="bg-gray-50 border border-gray-100 rounded-2xl 
                              rounded-bl-sm px-4 py-2.5">
                <Loader2 className="w-4 h-4 animate-spin text-gray-400" />
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        {/* Input */}
        <div className="px-4 py-3 border-t border-gray-100">
          <div className="flex gap-2 items-end">
            <textarea
              className="flex-1 resize-none rounded-xl border border-gray-200
                         px-3 py-2.5 text-sm text-gray-800 placeholder-gray-300
                         focus:outline-none focus:border-blue-300 focus:ring-2
                         focus:ring-blue-50 max-h-32"
              rows={1}
              placeholder="Describe what you're looking for…"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  send();
                }
              }}
            />
            <button
              onClick={send}
              disabled={loading || !input.trim()}
              className="p-2.5 rounded-xl bg-blue-600 text-white hover:bg-blue-700
                         disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
            >
              <Send className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>

      {/* Right — results panel */}
      <div className="flex-1 overflow-y-auto px-6 py-5">
        <div className="max-w-2xl mx-auto">
          {trials.length === 0 ? (
            <div className="text-center text-gray-200 mt-32 text-sm">
              <p className="text-3xl mb-3">📋</p>
              <p>Matched trials will appear here</p>
            </div>
          ) : (
            <>
              <p className="text-xs text-gray-400 mb-4">
                {trials.length} trial{trials.length !== 1 ? "s" : ""} matched
                — sorted by relevance
              </p>
              <div className="space-y-3">
                {trials.map((t) => (
                  <TrialCard key={t.nct_id} trial={t} />
                ))}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
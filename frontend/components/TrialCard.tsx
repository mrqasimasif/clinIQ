type Trial = {
  nct_id: string;
  title: string;
  phase: string | null;
  status: string | null;
  conditions: string[];
  sponsor: string | null;
  overall_score: number;
  criteria_breakdown: Record<string, boolean>;
  locations: { city: string; state: string }[] | null;
};

function ScoreBadge({ score }: { score: number }) {
  const pct = Math.round(score * 100);
  const color =
    pct >= 75 ? "bg-green-50 text-green-700" :
    pct >= 50 ? "bg-yellow-50 text-yellow-700" :
                "bg-gray-50 text-gray-500";
  return (
    <span className={`text-sm font-semibold px-2.5 py-1 rounded-full ${color}`}>
      {pct}% match
    </span>
  );
}

export default function TrialCard({ trial }: { trial: Trial }) {
  const topLocations = (trial.locations || []).slice(0, 3);

  return (
    <div className="bg-white border border-gray-100 rounded-xl p-4 
                    hover:border-blue-200 hover:shadow-sm transition-all">
      {/* Header */}
      <div className="flex items-start justify-between gap-3 mb-2">
        <div>
          <a
            href={`https://clinicaltrials.gov/study/${trial.nct_id}`}
            target="_blank"
            rel="noreferrer"
            className="text-xs font-mono text-blue-500 hover:underline"
          >
            {trial.nct_id}
          </a>
          <p className="text-sm font-medium text-gray-900 mt-0.5 leading-snug">
            {trial.title}
          </p>
        </div>
        <ScoreBadge score={trial.overall_score} />
      </div>

      {/* Tags */}
      <div className="flex flex-wrap gap-1.5 mb-3">
        {trial.phase && (
          <span className="text-xs bg-purple-50 text-purple-700 px-2 py-0.5 rounded">
            {trial.phase}
          </span>
        )}
        {trial.status && (
          <span className="text-xs bg-green-50 text-green-700 px-2 py-0.5 rounded">
            {trial.status}
          </span>
        )}
        {trial.conditions.slice(0, 2).map((c) => (
          <span key={c} className="text-xs bg-gray-50 text-gray-600 px-2 py-0.5 rounded">
            {c}
          </span>
        ))}
      </div>

      {/* Criteria breakdown */}
      {Object.keys(trial.criteria_breakdown).length > 0 && (
        <div className="flex flex-wrap gap-2 mb-3">
          {Object.entries(trial.criteria_breakdown).map(([k, pass]) => (
            <span
              key={k}
              className={`text-xs flex items-center gap-1 ${
                pass ? "text-green-600" : "text-red-400"
              }`}
            >
              {pass ? "✓" : "✗"} {k}
            </span>
          ))}
        </div>
      )}

      {/* Footer */}
      <div className="flex items-center justify-between text-xs text-gray-400 mt-1">
        <span>{trial.sponsor || "—"}</span>
        {topLocations.length > 0 && (
          <span>
            {topLocations.map((l) => `${l.city}, ${l.state}`).join(" · ")}
          </span>
        )}
      </div>
    </div>
  );
}
type Props = { filters: Record<string, unknown> };

const LABELS: Record<string, string> = {
  condition: "Condition",
  phase: "Phase",
  status: "Status",
  age_min: "Min age",
  age_max: "Max age",
  sex: "Sex",
  location_state: "State",
  location_city: "City",
  exclude_interventions: "Excluding",
};

export default function FilterBadges({ filters }: Props) {
  const active = Object.entries(filters).filter(
    ([k, v]) => v !== null && k !== "semantic_query" && k !== "keywords" && LABELS[k]
  );

  if (active.length === 0) return null;

  return (
    <div className="flex flex-wrap gap-2 px-4 py-2 border-b border-gray-100">
      {active.map(([key, val]) => (
        <span
          key={key}
          className="inline-flex items-center gap-1 text-xs font-medium
                     bg-blue-50 text-blue-700 px-2.5 py-1 rounded-full"
        >
          <span className="text-blue-400">{LABELS[key]}:</span>
          {Array.isArray(val) ? val.join(", ") : String(val)}
        </span>
      ))}
    </div>
  );
}
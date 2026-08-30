const STYLES = {
  verified: "text-sage bg-sage-soft",
  partially_supported: "text-clay bg-clay-soft",
  unsupported: "text-rust bg-rust-soft",
  unverified: "text-rust bg-rust-soft",
};

export default function VerdictStamp({ verdict }) {
  const key = (verdict || "unverified").toLowerCase();
  const cls = STYLES[key] || STYLES.unverified;

  return (
    <span className={`text-xs font-medium rounded-full px-3 py-1 ${cls}`}>
      {key.replace(/_/g, " ")}
    </span>
  );
}

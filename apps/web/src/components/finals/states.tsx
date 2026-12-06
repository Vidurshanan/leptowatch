export function Loading() {
  return <div className="py-24 text-center muted pulse">Loading live forecast…</div>;
}

export function ErrorBox({ msg }: { msg: string }) {
  return (
    <div className="card mx-auto mt-16 max-w-xl p-6 text-[14px]">
      <div className="serif text-[20px] font-semibold">Cannot reach the LeptoWatch API</div>
      <p className="muted mt-2">{msg}</p>
      <p className="mt-3">Start it with <code className="rounded bg-[#efe9dc] px-1.5 py-0.5">cd apps/api && python -m uvicorn app.main:app --port 8000</code>, then reload.</p>
    </div>
  );
}

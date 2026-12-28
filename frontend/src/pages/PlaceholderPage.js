import ShiftPanel from "../components/ShiftPanel";
import { clockWithSeconds } from "../lib/plantTime";
import { usePlantStatus } from "../lib/usePlantStatus";
import "./PlaceholderPage.css";

export default function PlaceholderPage() {
  const { data, failed } = usePlantStatus();

  return (
    <main className="page">
      <header className="page-header">
        <h1 className="page-title" data-testid="app-title">SORTINER</h1>
      </header>

      <div className="page-body">
        {data ? (
          <>
            <ShiftPanel current={data.current} />
            <section className="panel">
              <h2 className="panel-label">Backend health</h2>
              <p className="health" data-testid="health-status">{data.health.status.toUpperCase()}</p>
              <p className="panel-mono" data-testid="last-updated">
                Last updated {clockWithSeconds(data.current.serverTime)}
              </p>
              <p className="panel-mono" data-testid="plant-timezone">
                Plant time · {data.current.plantTimezone}
              </p>
            </section>
          </>
        ) : (
          <section className="panel">
            <p className="panel-mono" data-testid="loading-state">
              {failed ? "No data yet. Retrying." : "Loading…"}
            </p>
          </section>
        )}
      </div>

      {failed && data && (
        <p className="stale" role="status" data-testid="stale-notice">
          Not updating. Showing the last data received.
        </p>
      )}
    </main>
  );
}

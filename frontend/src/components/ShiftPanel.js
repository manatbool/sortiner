import { clock, day } from "../lib/plantTime";

export default function ShiftPanel({ current }) {
  const { shift, nextOpening } = current;

  if (!shift) {
    return (
      <section className="panel panel--closed" data-testid="shift-panel">
        <h2 className="panel-label">Current shift</h2>
        <p className="panel-big" data-testid="plant-closed">PLANT CLOSED</p>
        {nextOpening && (
          <p className="panel-mono" data-testid="next-opening">
            Opens {day(nextOpening)} {clock(nextOpening)}
          </p>
        )}
      </section>
    );
  }

  return (
    <section className="panel" data-testid="shift-panel">
      <h2 className="panel-label">Current shift</h2>
      <p className="panel-big" data-testid="shift-name">{shift.name}</p>
      <p className="panel-mono panel-hours" data-testid="shift-hours">
        {clock(shift.start)}–{clock(shift.end)}
      </p>
      <p className="panel-mono" data-testid="shift-date">Shift date {day(shift.shiftDate)}</p>
    </section>
  );
}

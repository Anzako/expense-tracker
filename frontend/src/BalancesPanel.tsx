import { useEffect, useState } from "react";
import { getGroupBalances } from "./api";
import type { GroupBalances } from "./api";
import { formatMoney } from "./money";

export default function BalancesPanel({ groupId }: { groupId: string }) {
  const [attempt, setAttempt] = useState(0);
  const [data, setData] = useState<GroupBalances | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    void getGroupBalances(groupId, controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setData(result);
      })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted)
          setError(
            cause instanceof Error
              ? cause.message
              : "Nie udało się pobrać rozliczeń.",
          );
      });
    return () => controller.abort();
  }, [groupId, attempt]);

  if (error)
    return (
      <div className="form-error" role="alert">
        <p>{error}</p>
        <button
          className="secondary"
          onClick={() => {
            setError("");
            setAttempt(attempt + 1);
          }}
        >
          Spróbuj ponownie
        </button>
      </div>
    );
  if (!data) return <p role="status">Wczytywanie rozliczeń…</p>;

  const names = new Map(
    data.balances.map((person) => [person.participant_id, person.display_name]),
  );
  return (
    <div className="balances-grid">
      <section
        className="panel balances-card"
        aria-labelledby="balance-heading"
      >
        <h2 id="balance-heading">Salda osób</h2>
        {data.balances.length === 0 && (
          <p>W tej grupie nie ma osób do rozliczenia.</p>
        )}
        <ul>
          {data.balances.map((person) => {
            const amount = BigInt(person.balance_minor);
            const label =
              amount > 0n
                ? "Do zwrotu"
                : amount < 0n
                  ? "Do zapłaty"
                  : "Na zero";
            return (
              <li key={person.participant_id}>
                <span>
                  {person.display_name}
                  {person.retired && <small>Osoba wycofana</small>}
                </span>
                <span
                  className="balance-value"
                  data-sign={
                    amount > 0n ? "plus" : amount < 0n ? "minus" : "zero"
                  }
                >
                  <strong>
                    {amount > 0n ? "+" : ""}
                    {formatMoney(amount)}
                  </strong>
                  <small>{label}</small>
                </span>
              </li>
            );
          })}
        </ul>
      </section>
      <section
        className="panel balances-card"
        aria-labelledby="transfer-heading"
      >
        <h2 id="transfer-heading">Kto komu ile</h2>
        <p>Propozycje przelewów na podstawie sald.</p>
        {data.transfers.length === 0 ? (
          <p>Nie ma kwot do wyrównania.</p>
        ) : (
          <ul>
            {data.transfers.map((transfer) => (
              <li
                key={
                  transfer.from_participant_id +
                  ":" +
                  transfer.to_participant_id
                }
              >
                <span>
                  {names.get(transfer.from_participant_id)} →{" "}
                  {names.get(transfer.to_participant_id)}
                </span>
                <strong>{formatMoney(BigInt(transfer.amount_minor))}</strong>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

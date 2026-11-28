import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import {
  cancelBalanceEntry,
  createBalanceEntry,
  getGroupBalances,
  listBalanceEntries,
} from "./api";
import type { BalanceEntryList, GroupBalances } from "./api";
import { formatMoney } from "./money";
import {
  beginSubmit,
  defaultEntryParties,
  endSubmit,
  canceledMark,
  entryAmountProblem,
  entryKindLabel,
  entryPartyError,
  formatSettlementDate,
  fullTransferAmount,
  owedMinor,
  partyByParticipant,
  partyLabels,
  settlementAmountMinor,
  todayIso,
  transferPayBlocker,
} from "./settlements";
import type { EntryKind } from "./settlements";

export default function BalancesPanel({ groupId }: { groupId: string }) {
  const [attempt, setAttempt] = useState(0);
  const [balances, setBalances] = useState<GroupBalances | null>(null);
  const [ledger, setLedger] = useState<BalanceEntryList | null>(null);
  const [error, setError] = useState("");
  const [actionError, setActionError] = useState("");
  const [pending, setPending] = useState(false);
  const [kind, setKind] = useState<EntryKind>("settlement");
  const [fromId, setFromId] = useState("");
  const [toId, setToId] = useState("");
  const [amountText, setAmountText] = useState("");
  const [settledOn, setSettledOn] = useState(() => todayIso());
  const [note, setNote] = useState("");
  const submitGuard = useRef(false);
  const actionErrorRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const controller = new AbortController();
    void Promise.all([
      getGroupBalances(groupId, controller.signal),
      listBalanceEntries(groupId, controller.signal),
    ])
      .then(([nextBalances, nextLedger]) => {
        if (controller.signal.aborted) return;
        setBalances(nextBalances);
        setLedger(nextLedger);
        const choice = defaultEntryParties(
          nextBalances.transfers,
          nextLedger.participants,
          nextLedger.actor_user_id,
        );
        const known = (participantId: string) =>
          nextLedger.participants.some(
            (person) => person.participant_id === participantId,
          );
        setFromId((current) =>
          known(current) ? current : choice.fromParticipantId,
        );
        setToId((current) =>
          known(current) ? current : choice.toParticipantId,
        );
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

  useEffect(() => {
    if (!actionError) return;
    actionErrorRef.current?.scrollIntoView({ block: "nearest" });
  }, [actionError]);

  async function runChange(action: () => Promise<unknown>) {
    if (!beginSubmit(submitGuard)) return;
    setPending(true);
    setActionError("");
    try {
      await action();
      setAttempt((value) => value + 1);
    } catch (cause: unknown) {
      setActionError(
        cause instanceof Error ? cause.message : "Nie udało się zapisać wpisu.",
      );
    } finally {
      endSubmit(submitGuard);
      setPending(false);
    }
  }

  if (error)
    return (
      <div className="form-error" role="alert">
        <p>{error}</p>
        <button
          className="secondary"
          type="button"
          onClick={() => {
            setError("");
            setAttempt(attempt + 1);
          }}
        >
          Spróbuj ponownie
        </button>
      </div>
    );
  if (!balances || !ledger) return <p role="status">Wczytywanie rozliczeń…</p>;
  const people = ledger.participants;

  const names = new Map(
    balances.balances.map((person) => [
      person.participant_id,
      person.display_name,
    ]),
  );
  const fromParty = partyByParticipant(people, fromId);
  const toParty = partyByParticipant(people, toId);
  const partyError = entryPartyError(
    ledger.actor_user_id,
    ledger.actor_is_owner,
    fromId,
    toId,
    fromParty?.user_id ?? null,
    toParty?.user_id ?? null,
    kind,
  );
  const cap =
    fromParty && toParty && fromParty.participant_id !== toParty.participant_id
      ? owedMinor(
          balances.transfers,
          fromParty.participant_id,
          toParty.participant_id,
        )
      : 0n;
  const labels = partyLabels(kind);

  function markPaid(
    fromParticipantId: string,
    toParticipantId: string,
    amountMinor: string,
  ) {
    const from = partyByParticipant(people, fromParticipantId);
    const to = partyByParticipant(people, toParticipantId);
    if (!from || !to) return;
    let amount: number;
    try {
      amount = fullTransferAmount(amountMinor);
    } catch (cause: unknown) {
      setActionError(
        cause instanceof Error
          ? cause.message
          : "Nie udało się odczytać kwoty.",
      );
      return;
    }
    const question = `Zapisać spłatę ${formatMoney(BigInt(amountMinor))} od ${from.display_name} do ${to.display_name}?`;
    if (!window.confirm(question)) return;
    void runChange(() =>
      createBalanceEntry(groupId, {
        kind: "settlement",
        from_participant_id: from.participant_id,
        to_participant_id: to.participant_id,
        amount_minor: amount,
        settled_on: todayIso(),
      }),
    );
  }

  function submitEntry(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (partyError) {
      setActionError(partyError);
      return;
    }
    if (!fromParty || !toParty) {
      setActionError("Wybierz obie osoby.");
      return;
    }
    let amount: number;
    try {
      amount = settlementAmountMinor(amountText);
    } catch (cause: unknown) {
      setActionError(
        cause instanceof Error ? cause.message : "Podaj kwotę wpisu.",
      );
      return;
    }
    const amountProblem = entryAmountProblem(kind, BigInt(amount), cap);
    if (amountProblem === "none") {
      setActionError("Płatnik nie jest teraz winien pieniędzy temu odbiorcy.");
      return;
    }
    if (amountProblem === "over") {
      setActionError(
        `Kwota spłaty przekracza ${formatMoney(cap)}, które płatnik jest teraz winien odbiorcy.`,
      );
      return;
    }
    const trimmed = note.trim();
    void runChange(async () => {
      await createBalanceEntry(groupId, {
        kind,
        from_participant_id: fromParty.participant_id,
        to_participant_id: toParty.participant_id,
        amount_minor: amount,
        settled_on: settledOn,
        ...(trimmed ? { note: trimmed } : {}),
      });
      setAmountText("");
      setNote("");
    });
  }

  const actionAlert = actionError ? (
    <div className="form-error" role="alert" ref={actionErrorRef}>
      {actionError}
    </div>
  ) : null;

  return (
    <div className="balances-layout">
      <div className="balances-grid">
        <section
          className="panel balances-card"
          aria-labelledby="balance-heading"
        >
          <h2 id="balance-heading">Salda osób</h2>
          {balances.balances.length === 0 && (
            <p>W tej grupie nie ma osób do rozliczenia.</p>
          )}
          <ul>
            {balances.balances.map((person) => {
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
          {balances.transfers.length === 0 ? (
            <p>Nie ma kwot do wyrównania.</p>
          ) : (
            <ul>
              {balances.transfers.map((transfer) => {
                const from = partyByParticipant(
                  people,
                  transfer.from_participant_id,
                );
                const to = partyByParticipant(
                  people,
                  transfer.to_participant_id,
                );
                const blocker = transferPayBlocker(
                  ledger.actor_user_id,
                  ledger.actor_is_owner,
                  from,
                  to,
                );
                return (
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
                    <span className="transfer-actions">
                      <strong>
                        {formatMoney(BigInt(transfer.amount_minor))}
                      </strong>
                      {blocker ? (
                        <small>{blocker}</small>
                      ) : (
                        <button
                          className="secondary"
                          type="button"
                          disabled={pending}
                          onClick={() =>
                            markPaid(
                              transfer.from_participant_id,
                              transfer.to_participant_id,
                              transfer.amount_minor,
                            )
                          }
                        >
                          Oznacz jako spłacone
                        </button>
                      )}
                    </span>
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      </div>
      <section
        className="panel balances-card settlement-panel"
        aria-labelledby="entry-heading"
      >
        <h2 id="entry-heading">Długi i spłaty</h2>
        <p>
          Dług obniża saldo osoby winnej i podnosi saldo drugiej. Spłata działa
          odwrotnie i nie może przekroczyć proponowanego przelewu.
        </p>
        {people.length < 2 ? (
          <>
            <p>Potrzebne są dwie osoby w grupie.</p>
            {actionAlert}
          </>
        ) : (
          <form className="settlement-form" onSubmit={submitEntry}>
            <fieldset className="kind-choice wide">
              <legend>Rodzaj</legend>
              <label>
                <input
                  type="radio"
                  name="entry-kind"
                  value="debt"
                  checked={kind === "debt"}
                  onChange={() => setKind("debt")}
                />
                Dług
              </label>
              <label>
                <input
                  type="radio"
                  name="entry-kind"
                  value="settlement"
                  checked={kind === "settlement"}
                  onChange={() => setKind("settlement")}
                />
                Spłata
              </label>
            </fieldset>
            <label>
              {labels.from}
              <select
                value={fromId}
                onChange={(event) => setFromId(event.target.value)}
                required
              >
                {people.map((person) => (
                  <option
                    key={person.participant_id}
                    value={person.participant_id}
                  >
                    {person.display_name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              {labels.to}
              <select
                value={toId}
                onChange={(event) => setToId(event.target.value)}
                required
              >
                {people.map((person) => (
                  <option
                    key={person.participant_id}
                    value={person.participant_id}
                  >
                    {person.display_name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Kwota (zł)
              <input
                inputMode="decimal"
                value={amountText}
                onChange={(event) => setAmountText(event.target.value)}
                placeholder="0,00"
                required
              />
            </label>
            <label>
              Data
              <input
                type="date"
                value={settledOn}
                onChange={(event) => setSettledOn(event.target.value)}
                required
              />
            </label>
            <label className="wide">
              Notatka (opcjonalnie)
              <input
                value={note}
                maxLength={200}
                onChange={(event) => setNote(event.target.value)}
              />
            </label>
            <p className="split-note wide">
              {partyError
                ? partyError
                : kind === "debt"
                  ? "Dług obniża saldo pierwszej osoby i podnosi saldo drugiej."
                  : cap > 0n
                    ? `Najwyżej ${formatMoney(cap)} przy obecnym saldzie.`
                    : "Ta para nie ma teraz proponowanego przelewu."}
            </p>
            {actionAlert}
            <div className="wide">
              <button className="primary" type="submit" disabled={pending}>
                {pending
                  ? "Zapisuję…"
                  : kind === "debt"
                    ? "Dodaj dług"
                    : "Dodaj spłatę"}
              </button>
            </div>
          </form>
        )}
        <h3 id="entry-list-heading">Ostatnie wpisy</h3>
        <p className="split-note">Najnowsze wpisy, najwyżej {ledger.limit}.</p>
        {ledger.entries.length === 0 ? (
          <p>Nie ma jeszcze zapisanych wpisów.</p>
        ) : (
          <ul aria-labelledby="entry-list-heading">
            {ledger.entries.map((row) => {
              const label = entryKindLabel(row.kind);
              return (
                <li
                  key={row.id}
                  className={
                    row.canceled_at ? "settlement-canceled" : undefined
                  }
                >
                  <span>
                    {label}: {row.from_display_name} → {row.to_display_name}
                    <small>
                      {formatSettlementDate(row.settled_on)}
                      {row.note ? ` · ${row.note}` : ""}
                      {row.canceled_at ? ` · ${canceledMark(row.kind)}` : ""}
                    </small>
                  </span>
                  <span className="transfer-actions">
                    <strong>{formatMoney(BigInt(row.amount_minor))}</strong>
                    {row.can_cancel && (
                      <button
                        className="secondary"
                        type="button"
                        disabled={pending}
                        onClick={() => {
                          const question = `Anulować ${label === "Dług" ? "dług" : "spłatę"} ${formatMoney(BigInt(row.amount_minor))} od ${row.from_display_name} do ${row.to_display_name}?`;
                          if (!window.confirm(question)) return;
                          void runChange(() =>
                            cancelBalanceEntry(groupId, row.id),
                          );
                        }}
                      >
                        Anuluj
                      </button>
                    )}
                  </span>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}

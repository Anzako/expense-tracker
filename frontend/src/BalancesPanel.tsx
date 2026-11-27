import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import {
  cancelSettlement,
  createSettlement,
  getGroupBalances,
  listSettlements,
} from "./api";
import type { GroupBalances, SettlementList } from "./api";
import { formatMoney } from "./money";
import {
  beginSubmit,
  defaultSettlementParties,
  endSubmit,
  formatSettlementDate,
  fullTransferAmount,
  memberByParticipant,
  memberByUser,
  owedMinor,
  settlementAmountMinor,
  settlementPartyError,
  todayIso,
  transferPayBlocker,
} from "./settlements";

export default function BalancesPanel({ groupId }: { groupId: string }) {
  const [attempt, setAttempt] = useState(0);
  const [balances, setBalances] = useState<GroupBalances | null>(null);
  const [ledger, setLedger] = useState<SettlementList | null>(null);
  const [error, setError] = useState("");
  const [actionError, setActionError] = useState("");
  const [pending, setPending] = useState(false);
  const [payerId, setPayerId] = useState("");
  const [receiverId, setReceiverId] = useState("");
  const [amountText, setAmountText] = useState("");
  const [settledOn, setSettledOn] = useState(() => todayIso());
  const [note, setNote] = useState("");
  const submitGuard = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    void Promise.all([
      getGroupBalances(groupId, controller.signal),
      listSettlements(groupId, controller.signal),
    ])
      .then(([nextBalances, nextLedger]) => {
        if (controller.signal.aborted) return;
        setBalances(nextBalances);
        setLedger(nextLedger);
        const choice = defaultSettlementParties(
          nextBalances.transfers,
          nextLedger.members,
          nextLedger.actor_user_id,
        );
        setPayerId((current) => current || choice.payerUserId);
        setReceiverId((current) => current || choice.receiverUserId);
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

  async function runChange(action: () => Promise<unknown>) {
    if (!beginSubmit(submitGuard)) return;
    setPending(true);
    setActionError("");
    try {
      await action();
      setAttempt((value) => value + 1);
    } catch (cause: unknown) {
      setActionError(
        cause instanceof Error
          ? cause.message
          : "Nie udało się zapisać spłaty.",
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
  const accounts = ledger;

  const names = new Map(
    balances.balances.map((person) => [
      person.participant_id,
      person.display_name,
    ]),
  );
  const payer = memberByUser(accounts.members, payerId);
  const receiver = memberByUser(accounts.members, receiverId);
  const partyError = settlementPartyError(
    accounts.actor_user_id,
    accounts.actor_is_owner,
    payerId,
    receiverId,
  );
  const cap =
    payer && receiver && payer.user_id !== receiver.user_id
      ? owedMinor(
          balances.transfers,
          payer.participant_id,
          receiver.participant_id,
        )
      : 0n;

  function markPaid(
    fromParticipantId: string,
    toParticipantId: string,
    amountMinor: string,
  ) {
    const from = memberByParticipant(accounts.members, fromParticipantId);
    const to = memberByParticipant(accounts.members, toParticipantId);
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
      createSettlement(groupId, {
        payer_user_id: from.user_id,
        receiver_user_id: to.user_id,
        amount_minor: amount,
        settled_on: todayIso(),
      }),
    );
  }

  function submitSettlement(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (partyError) {
      setActionError(partyError);
      return;
    }
    if (!payer || !receiver) {
      setActionError("Wybierz płatnika i odbiorcę.");
      return;
    }
    let amount: number;
    try {
      amount = settlementAmountMinor(amountText);
    } catch (cause: unknown) {
      setActionError(
        cause instanceof Error ? cause.message : "Podaj kwotę spłaty.",
      );
      return;
    }
    if (BigInt(amount) > cap) {
      setActionError(
        cap > 0n
          ? `Kwota spłaty przekracza ${formatMoney(cap)}, które płatnik jest teraz winien odbiorcy.`
          : "Płatnik nie jest teraz winien pieniędzy temu odbiorcy.",
      );
      return;
    }
    const trimmed = note.trim();
    void runChange(async () => {
      await createSettlement(groupId, {
        payer_user_id: payer.user_id,
        receiver_user_id: receiver.user_id,
        amount_minor: amount,
        settled_on: settledOn,
        ...(trimmed ? { note: trimmed } : {}),
      });
      setAmountText("");
      setNote("");
    });
  }

  return (
    <div className="balances-layout">
      {actionError && (
        <div className="form-error" role="alert">
          {actionError}
        </div>
      )}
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
                const from = memberByParticipant(
                  accounts.members,
                  transfer.from_participant_id,
                );
                const to = memberByParticipant(
                  accounts.members,
                  transfer.to_participant_id,
                );
                const blocker = transferPayBlocker(
                  accounts.actor_user_id,
                  accounts.actor_is_owner,
                  from?.user_id ?? null,
                  to?.user_id ?? null,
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
        aria-labelledby="settlement-heading"
      >
        <h2 id="settlement-heading">Spłaty</h2>
        <p>Zapisana spłata zmniejsza dług płatnika wobec odbiorcy.</p>
        {accounts.members.length < 2 ? (
          <p>Do zapisania spłaty potrzebne są dwa konta w grupie.</p>
        ) : (
          <form className="settlement-form" onSubmit={submitSettlement}>
            <label>
              Płatnik
              <select
                value={payerId}
                onChange={(event) => setPayerId(event.target.value)}
                required
              >
                {accounts.members.map((member) => (
                  <option key={member.user_id} value={member.user_id}>
                    {member.display_name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Odbiorca
              <select
                value={receiverId}
                onChange={(event) => setReceiverId(event.target.value)}
                required
              >
                {accounts.members.map((member) => (
                  <option key={member.user_id} value={member.user_id}>
                    {member.display_name}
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
              Data spłaty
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
                : cap > 0n
                  ? `Najwyżej ${formatMoney(cap)} przy obecnym saldzie.`
                  : "Ta para nie ma teraz proponowanego przelewu."}
            </p>
            <div className="wide">
              <button className="primary" type="submit" disabled={pending}>
                {pending ? "Zapisuję…" : "Dodaj spłatę"}
              </button>
            </div>
          </form>
        )}
        <h3 id="settlement-list-heading">Ostatnie spłaty</h3>
        <p className="split-note">
          Najnowsze spłaty, najwyżej {accounts.limit}.
        </p>
        {accounts.settlements.length === 0 ? (
          <p>Nie ma jeszcze zapisanych spłat.</p>
        ) : (
          <ul aria-labelledby="settlement-list-heading">
            {accounts.settlements.map((row) => (
              <li
                key={row.id}
                className={row.canceled_at ? "settlement-canceled" : undefined}
              >
                <span>
                  {row.payer_display_name} → {row.receiver_display_name}
                  <small>
                    {formatSettlementDate(row.settled_on)}
                    {row.note ? ` · ${row.note}` : ""}
                    {row.canceled_at ? " · Anulowana" : ""}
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
                        const question = `Anulować spłatę ${formatMoney(BigInt(row.amount_minor))} od ${row.payer_display_name} do ${row.receiver_display_name}?`;
                        if (!window.confirm(question)) return;
                        void runChange(() => cancelSettlement(groupId, row.id));
                      }}
                    >
                      Anuluj spłatę
                    </button>
                  )}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

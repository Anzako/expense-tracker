import assert from "node:assert/strict";
import test from "node:test";
import {
  activeNameTaken,
  choosePayer,
  findParticipantByName,
  initialPayerField,
  normaliseParticipantName,
  participantNameKey,
} from "./names.ts";

const people = [
  { id: "1", display_name: "Hania" },
  { id: "2", display_name: "Hania Maria" },
  { id: "3", display_name: "Łukasz" },
];

test("normalises ends and internal whitespace without changing case", () => {
  assert.equal(normaliseParticipantName("  Hania   Maria \n"), "Hania Maria");
  assert.equal(normaliseParticipantName("\tŁukasz\t"), "Łukasz");
  assert.equal(participantNameKey(" Hania "), participantNameKey("hania"));
  assert.equal(participantNameKey("ŁUKASZ"), participantNameKey("łukasz"));
  assert.equal(participantNameKey("   "), "");
});

test("finds an existing person instead of treating the name as new", () => {
  assert.equal(findParticipantByName(people, " hania ")?.id, "1");
  assert.equal(findParticipantByName(people, "HANIA MARIA")?.id, "2");
  assert.equal(findParticipantByName(people, "Ola"), undefined);
  assert.equal(findParticipantByName(people, "  "), undefined);
  assert.equal(activeNameTaken(people, "Łukasz"), true);
  assert.equal(activeNameTaken(people, "Łukasz", "3"), false);
});

test("choosePayer reuses a typed name and keeps an explicit pick", () => {
  assert.deepEqual(choosePayer(people, "  hania ", null), {
    payer_participant_id: "1",
  });
  const twins = [
    { id: "a", display_name: "Ala" },
    { id: "b", display_name: "Ala" },
  ];
  assert.deepEqual(choosePayer(twins, "Ala", "b"), {
    payer_participant_id: "b",
  });
  assert.deepEqual(choosePayer(people, "  Beata   Maria ", null), {
    payer_name: "Beata Maria",
  });
  assert.throws(() => choosePayer(people, "   ", null), /Wskaż, kto zapłacił/);
});

test("a changed query does not keep a stale selected person", () => {
  assert.deepEqual(choosePayer(people, "Ola", "2"), { payer_name: "Ola" });
  assert.deepEqual(choosePayer(people, "Hania", "2"), {
    payer_participant_id: "1",
  });
});

test("initial payer field uses the current name and keeps a retired id", () => {
  const renamed = [{ id: "1", display_name: "Hanna" }];
  const field = initialPayerField(renamed, { payerId: "1", payer: "Hania" });
  assert.deepEqual(field, { payerId: "1", query: "Hanna" });
  assert.deepEqual(choosePayer(renamed, field.query, field.payerId), {
    payer_participant_id: "1",
  });

  const retired = initialPayerField([{ id: "ja", display_name: "Ja" }], {
    payerId: "retired",
    payer: "Hania",
  });
  assert.deepEqual(retired, { payerId: "retired", query: "Hania" });
  assert.notEqual(retired.payerId, "ja");
  assert.deepEqual(
    choosePayer(
      [{ id: "ja", display_name: "Ja" }],
      retired.query,
      retired.payerId,
      retired.query,
    ),
    { payer_participant_id: "retired" },
  );
});

test("nbsp, narrow nbsp and dotted I match the Python key", () => {
  assert.equal(normaliseParticipantName("Ha\u00a0nia"), "Ha nia");
  assert.equal(participantNameKey("Ha\u00a0nia"), "ha nia");
  assert.equal(participantNameKey("Ha\u202fnia"), participantNameKey("Ha nia"));
  assert.equal(participantNameKey("İpek"), "i\u0307pek");
  assert.equal(participantNameKey("İPEK"), participantNameKey("İpek"));
});

import { expect, test } from "vitest";
import { forInput, isReminder, readReminder } from "./remind";

const now = new Date(2026, 11, 28, 18, 30); // a Monday evening
const read = (text: string) => { const r = readReminder(text, now); return [r.text, r.due && forInput(r.due)]; };

test("words and time are told apart", () => {
  expect(read("Remind me to call the bank tomorrow at 9")).toEqual(["Call the bank", "2026-12-29T09:00"]);
  expect(read("remind me in 10 minutes to check the oven")).toEqual(["Check the oven", "2026-12-28T18:40"]);
  expect(read("Please remind me about the rent on Friday at 6:15 pm")).toEqual(["The rent", "2027-01-01T18:15"]);
  expect(read("remind me to water the plants in an hour")).toEqual(["Water the plants", "2026-12-28T19:30"]);
  expect(read("remind me to lock up tonight at 9")).toEqual(["Lock up", "2026-12-28T21:00"]);
});

test("a time that has passed means the next one", () => {
  expect(read("remind me to stretch at 5 pm")).toEqual(["Stretch", "2026-12-29T17:00"]);
  expect(read("remind me to file the report monday")).toEqual(["File the report", "2027-01-04T09:00"]);
});

test("no time leaves the time to the person, and other requests are not reminders", () => {
  expect(read("remind me to look at 42 invoices")).toEqual(["Look at 42 invoices", null]);
  expect(read("remind me to look at 5 invoices at 4pm")).toEqual(["Look at 5 invoices", "2026-12-29T16:00"]);
  expect(isReminder("Write a reminder email to my landlord")).toBe(false);
  expect(isReminder("remind me to pay")).toBe(true);
});

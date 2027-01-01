# Booking Desk and Machine Manager comparison

**Result** — One Odoo 20 add-on, `odoo_temp` version `20.0.2.0.0`, with two menus and a linked booking-to-dispatch workflow. See [setup and operating instructions](README.md).

## Sources and scope

- **GitHub** — [JayAmbaliya81/odoo_temp, main at f12fd3b](https://github.com/JayAmbaliya81/odoo_temp/commit/f12fd3b36abecb5243cd77caa922c0b71925a459). The requested URL and the existing clone's hyphenated origin returned the same main commit. Fetch and fast-forward check found no newer changes. The separate `person4-accounting` branch was outside the comparison.
- **Local** — The standalone `agri_machine_manager` directory (version `20.0.1.0.0`) had no Git history. The adjacent `odoo_temp` clone already contained an uncommitted partial integration. Nine copied Python and XML files matched the standalone files apart from line endings. The combined manifest, imports and permissions in progress were retained and completed.
- **Git outcome** — Integrated on the local branch `integrate/booking-dispatch`. There was no second branch of local machine history to merge and no Git conflict markers from the fetch. The conflicts were in model definitions, identifiers, access and behavior. No push or live database upgrade was performed.

## Functional differences

| Area | GitHub main | Local Machine Manager | Combined behavior |
|---|---|---|---|
| Farmer and location | Farmer and Sarpanch contacts, districts, 40 seeded villages and field profiles | Generic contact, simple village name and free-text field | Both use the same contact and district-aware village. Dispatch receives the saved plot name and acres. |
| Area and rates | District conversion, crop, standard and agreed group rates, participants | Entered acres, group flag and priority reason | Booking Desk owns area and pricing. The queue receives an acreage snapshot and group tag. Priority requires a reason. |
| Intake | Numbered requests from phone, missed call, voice note or walk-in, preferred time and Kanban | Manual jobs with optional external reference | Confirmation creates one linked job for supported machinery. The original request time sets queue order. Manual jobs remain available. |
| Scheduling | Staff could mark requests scheduled without assigning resources | FIFO list, calendar, machine, implement, operator and travel checks | Linked jobs and manual jobs share conflict checks. The preferred time is visible to dispatchers and does not hold a slot. |
| Disruption | No rain or breakdown state | Rain delay, blocking, rescheduling and contact flag | A released slot disappears from the booking. The request returns to Confirmed and shows the detailed dispatch status. Rescheduling revalidates the slot. |
| Completion | Manual status changes | Confirmed cumulative meters and calculated hours | Dispatch completion advances the linked request only after valid readings update the meter. |
| Maintenance | No fleet or stock workflow | Native equipment and requests, service interval, daily scan, breakdown activities and spare parts | The same engine hours drive preventive alerts. Repair and service affect assigned work. Release remains manual. |
| Communication | Hindi text and follow-up notes in Chatter | Farmer contact pending flag | The message uses the reserved start when available, otherwise the preference. Labels distinguish logging from delivery. No SMS or WhatsApp gateway is included. |
| Follow-up | Call-note wizard | One straw reaper follow-up per completed combine job | Both are available. The reaper job is a separate, manually requested dispatch with no invented rate. |

## Resolutions and workflow

| Booking Desk service | Dispatch service | Required assignment |
|---|---|---|
| `tractor_rotavator` | `rotavator` | Tractor, rotavator and operator |
| `seed_drill` | `seed_drill` | Tractor, drill and operator |
| `combine_harvester` | `combine` | Combine and operator |
| `small_tools` | None | Original manual desk workflow |
| None | `straw_reaper` | Tractor, reaper and operator |

- **Ownership.** `dharti.booking.dispatch_id` links a request to a unique `agri.schedule`. Reconfirming a queued request reuses the link. Linked intake details are locked. Cancelling from either side releases a waiting job. Resetting the cancelled booking clears its link and confirmation fields, preserves the old job's reference and allows a new confirmation.
- **Status.** Queued, Rain Delayed and Blocked map to Confirmed. Planned maps to Scheduled. In Progress, Done and Cancelled carry through. The booking form blocks manual status changes for linked work. A same-village slot may start as another ends. Different villages require the larger configured buffer, 45 minutes by default.
- **Shared configuration.** Removed the duplicate `agri.village` and routed both menus to `dharti.village`. Fixed the access group, concurrency guard and maintenance form references to use `odoo_temp`. Registered both wizards, test suites, the guard and daily cron. Added HR, Maintenance and Stock dependencies and declared the standalone module incompatible.
- **Access.** Booking access is limited to active companies and company-neutral bookings. The original internal-user booking permissions remain within that scope. A machine booking needs an active company to enter dispatch. Desk users can queue or withdraw their request without receiving fleet privileges. The machine manager role implies broad native HR, maintenance and inventory rights.
- **Existing data.** Confirmed requests from before the upgrade can be queued with **Queue for Dispatch**. No historical slots or meter readings are fabricated. Older scheduled and in-progress desk requests without links can finish manually. Do not install both add-ons together. Existing standalone fleet data requires a separate migration and village reconciliation.

## Verification

Tested using the installed Odoo 20.0 build 20261210 and local PostgreSQL 18, using two disposable databases and an isolated filestore.

| Check | Result |
|---|---|
| Install GitHub main, then upgrade to the merged module | Passed. The first integration run passed both original suites (13 tests). The final upgrade run passed all 20 add-on tests. |
| Install the combined module on an empty database | Passed. Odoo reported 22 passes including two web tests. A dependency warning about requested time led to a correction and a regression assertion. All 20 add-on tests passed again after the correction. |
| Static checks | Python compiled, all 19 manifest resources existed, XML parsed with 124 distinct record and menu IDs, CSV row widths and IDs checked. |

The suite now covers booking conversion and pricing, Chatter, small-tool status changes, machine service mapping, linked and manual resource contention, travel time, rain and rescheduling, staff and company access, meter completion, maintenance, stock warnings and follow-ups. The original manual status test uses small tools. The seed-drill workflow now runs through a real reservation.

Odoo logged Windows file access errors during garbage collection of temporary test attachments. These did not fail the tests. No browser walkthrough, simultaneous two-session reservation test or migration of a populated standalone database was run. FIFO priority remains a staff decision. Weather reports and contacting farmers are manual. Billing, payroll and automated outbound messaging are outside this integration.

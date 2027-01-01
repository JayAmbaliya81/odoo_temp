# Dharti Agri Rentals

Odoo 20 add-on `odoo_temp`. The Booking Desk records the farmer's request. Agri Machine Manager handles fleet assignments, weather delays, engine readings, maintenance and follow-up work. See the [functional comparison and merge report](MERGE_REPORT.md) for changes to both versions.

## Install or upgrade

Use a backed-up test database first. Keep the directory named `odoo_temp` directly under a configured add-ons path. Restart Odoo after replacing Python code. Install **Dharti Agri Rentals** in Apps or run one of these commands with the appropriate configuration and database.

```sh
# New installation
./odoo-bin -c /path/to/odoo.conf -d TEST_DB -i odoo_temp --stop-after-init

# Upgrade an existing Booking Desk installation and run this module's tests
./odoo-bin -c /path/to/odoo.conf -d TEST_DB -u odoo_temp --test-tags=/odoo_temp --stop-after-init
```

Dependencies include Contacts, Mail, Employees, Maintenance and Inventory. Install only the combined module. The standalone `agri_machine_manager` defines the same fleet models. If it is already installed, plan a separate migration of village references, dispatch records, permissions and XML IDs on a database copy before switching. This module does not migrate a standalone installation. Uninstalling it could delete existing records.

## Prepare the fleet

1. Assign Booking Desk Staff or Booking Desk Manager for intake and configuration. Assign **Agri Machine Manager** only to dispatchers who should also have HR Officer, Maintenance Equipment Manager and Inventory User privileges. Check active companies and each user's time zone.
2. In Dharti Booking Desk, check districts, conversion factors, villages, farmer contacts, saved fields and rates. The module includes 40 Indore villages and three group rate plans.
3. Set up a native Maintenance team with a mechanic who has an internal account. Under Agri Machine Manager, add equipment with a unique company code, category, meter, last service reading, actual interval, team and mechanic. Each asset gets a native equipment record. Set the interval to zero for unpowered implements.
4. Add or update employees as operators. Avoid duplicating existing employees. Set their current availability before scheduling. The optional [equipment](sample_data/equipment.csv) and [operator](sample_data/operators.csv) CSVs are manual import templates. Replace sample counts and meter readings before import.
5. Configure tracked products in Inventory, record on-hand stock and set minimum quantities under Equipment → Spare Parts. Warnings use company stock. A checklist does not reserve inventory.

## From inquiry to completion

1. Open Dharti Booking Desk → Bookings → All Bookings. Choose the farmer, field, village, service and preferred time. Check acres, group details and pricing. Confirm to queue a machine request. Small tools use the original desk actions.
2. A machine manager can select **Open Dispatch** or use Agri Machine Manager → Fair Queue. For an older confirmed request without a linked job, click **Queue for Dispatch** first. Avoid entering it again as a manual job.
3. Assign a matching machine, implement if needed, available operator and start/end times. Click **Schedule**. The calendar displays work slots. Overlaps and inter-village travel gaps are validated on the server. FIFO ordering guides staff but does not force a selection. A priority tag requires a reason.
4. Use **Rain Delay** to release a slot. A breakdown or unavailable operator may also block an assignment. Correct availability or reassign resources and use **Reschedule**. Contact the farmer and clear the pending flag manually. Log the revised Hindi confirmation and follow-up calls in Chatter.
5. Start the job, enter cumulative start and end readings and confirm them before completion. Completion updates the machine meter and the linked booking. A completed combine job can create or reopen a single straw reaper follow-up.
6. To correct the copied intake details, cancel a waiting job, reset the booking to Inquiry, correct it and confirm again. The cancelled job retains the booking number. In-progress and completed jobs cannot be cancelled.

## Maintenance

The meter threshold triggers a preventive request and a daily check catches outstanding alerts. Service Due is a warning. **Start Service** blocks assigned waiting work. **Report Breakdown** requires a mechanic, creates or reuses a corrective request and flags affected jobs for farmer contact. Complete servicing in Maintenance to update the service baseline. After physical checks, use **Release Machine** and reschedule blocked jobs. Reconcile any partial work and meter use before redispatching.

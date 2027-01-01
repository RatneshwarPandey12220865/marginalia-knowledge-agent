---
series: on-call-guide
version: 2
format: md
groups: engineering
---
# On-call guide for the device cloud

For engineers who look after the device cloud outside working hours.

## Shifts

A shift lasts one week and starts on Monday at 10:00. You get INR 6,000 per shift, and INR 1,200 for each call between 22:00 and 6:00. After a night call you can start later on the next day.

## First steps in an incident

1. Confirm the alarm in the pager within ten minutes.
2. Open a channel with the name of the incident.
3. Look at the dashboard "Ingest". Most incidents start there.
4. If customers lose data, call the duty manager at once.

## Rolling back a release

Run `cloudctl rollback --to previous` in the release repository. It takes about four minutes. Database changes are not rolled back, so check the release notes first.

## Message queue is full

If the queue has more than two million messages, stop the reporting jobs first. They can catch up later. Then double the number of consumers. Do not delete messages, because they contain measurements that customers have paid for.

## After the incident

Write a review within three working days. Describe what happened, what helped and what we will change. It never names a guilty person.

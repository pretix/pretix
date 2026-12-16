The permission handling of this plugin regularly comes up in AI-generated security reports, therefore we'd like to explain how it is supposed to work.

There are two levels at play here, organizer level and event level.
Bank transfer imports can be uploaded at both levels.

- Bank transfer transactions can be imported on event level by users with "write orders" permission on that event.
  They are visible within that event only, and only visible to users holding "read orders" permission to that event.

- Bank transfer transactions can be imported on organizer level by users with "write orders" permission on ANY event within the organizer.
  They are visible only on the organizer level, and visible to all users holding "read orders" permission to ANY event within the organizer.

The API applies the same restrictions.

Bank refund exports can also be created at both levels.
In contrast to imports, they are visible on *both* levels:

- Bank transfer exports created on event level are visible on event level to users with "read orders" permission to that event.
  They can be created and downloaded by users with "write orders" permission on that event.
 
- Bank transfer exports created on event level are *also* visible on organizer level to users with "read orders" permission to ALL events within the organizer.

- Bank transfer exports created on organizer level are visible on organizer level only and to users with "read orders" permission on ALL events within the organizer.
  They can be created and downloaded by users with "write orders" permission on ALL events in the organizer.


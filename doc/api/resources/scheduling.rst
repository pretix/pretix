Scheduling
==========

.. note:: This API is only available when the plugin **pretix-scheduling** is installed (pretix Hosted and Enterprise only).

The scheduling plugin lets you book people, rooms, equipment, and other resources for the dates of your event.
Resources belong to a resource type, which defines the emails sent when a resource is booked, and the properties they can have, such as a guide's language.
A resource's availability is defined by rules, which repeat on certain weekdays across a date range, and shifts, which cover a single period of time.
A planning books a resource for a date to fill one of its requirements.
Resource can have one or more managers, depending on their type, who is invited by email.

The plugin exposes a REST API that requires the usual :ref:`rest-auth`.

Type resource
-------------

The type resource contains the following public fields:

.. rst-class:: rest-resource-table

===================================== ========================== =======================================================
Field                                 Type                       Description
===================================== ========================== =======================================================
id                                    integer                    Internal ID in pretix
name                                  multi-lingual string       Type name
name_plural                           multi-lingual string       Plural form of the type's name
slug                                  string                     Slug form of the type's name, only writeable when creating a resource type.  Must be unique to the organizer
canceled_email_subject                multi-lingual string       Template for canceled planning email subject, available placeholders are: ``organizer``, ``resource_type``, ``resource``, and ``subevent``.
canceled_email_template               multi-lingual string       Template for canceled planning email, available placeholders are: ``booking_start``, ``booking_end``, ``organizer``, ``resource``, and ``subevent``.
confirmation_email_subject            multi-lingual string       Template for confirmation email subject, available placeholders are: ``organizer``, ``resource_type``, ``resource``, and ``subevent``.
confirmation_email_template           multi-lingual string       Template for confirmation email, available placeholders are: ``booking_start``, ``booking_end``, ``organizer``, ``resource_type``, and ``resource``.
confirmation_pending_email_subject    multi-lingual string       Template for pending confirmation email subject, available placeholders are: ``organizer``, ``resource_type``, ``resource``, and ``subevent``.
confirmation_pending_email_template   multi-lingual string       Template for pending confirmation mail, available placeholders are: ``booking_start``, ``booking_end``, ``organizer``, ``resource_type``, ``resource``, ``url_available``, and ``url_unavailable``.
subevent_moved_email_subject          multi-lingual string       Template for moved subevent email subject, available placeholders are: ``organizer``, ``subevent``, ``resource_type``, and ``resource``.
subevent_moved_email_template         multi-lingual string       Template for moved subevent email, available placeholders are: ``organizer``, ``subevent``, ``resource_type``, ``resource``, ``old_booking_start``, ``old_booking_end``, ``new_booking_start``, and ``new_booking_end``.
is_human                              boolean                    Does the resource represent a human (read-only after creation)
===================================== ========================== =======================================================

Property resource
-----------------

The property resource contains the following public fields:

.. rst-class:: rest-resource-table

===================================== ========================== =======================================================
Field                                 Type                       Description
===================================== ========================== =======================================================
id                                    integer                    Internal ID in pretix
name                                  string                     Property name.  Must be unique within the resource type.
===================================== ========================== =======================================================

Property value resource
-----------------------

The value resource contains the following public fields:

.. rst-class:: rest-resource-table

===================================== ========================== =======================================================
Field                                 Type                       Description
===================================== ========================== =======================================================
id                                    integer                    Internal ID in pretix
value                                 string                     Value's human-readable name.  Must be unique within the property.
===================================== ========================== =======================================================

Resource resource
-----------------

The resource resource contains the following public fields:

.. rst-class:: rest-resource-table

===================================== ====================================== =======================================================
Field                                 Type                                   Description
===================================== ====================================== =======================================================
id                                    integer                                Internal ID in pretix
type                                  integer                                Internal ID for resource type in pretix (read-only after creation)
property_values                       list of ``{id, property, value}``      Property values assigned to the resource.  When writing there are 3 shorthands which can be used: ``{"property": 2, "value": "My value"}``, ``{"id": 2, "property": 2}``, and ``{"id": 2}``.
name                                  string                                 Resource name
locale                                string                                 The locale used for communication with this resource
active                                boolean                                Deleted resources will have this set to false
phone                                 string                                 The resource's phone number (or ``null``). Ignored and left out of responses when ``type.is_human`` is ``false``
address                               string                                 The resource's address. Ignored and left out of responses when ``type.is_human`` is ``false``
notification_email                    string                                 The email address to send planning change emails to.  Ignored and left out of responses when ``type.is_human`` is ``true``
confirmation_required                 boolean                                Does this resource require confirmation when a planning is created for it.
can_invoice                           boolean                                Can this resource invoice the organizer?
external_identifier                   string                                 External ID of the resource (or ``null``)
===================================== ====================================== =======================================================

Manager invite resource
-----------------------

The manager invite resource contains the following public fields:

.. rst-class:: rest-resource-table

===================================== ========================== =======================================================
Field                                 Type                       Description
===================================== ========================== =======================================================
id                                    integer                    Internal ID in pretix
email                                 string                     The invitee's email address.  Existing user email addresses will cause a 303 with the Location header set to the appropriate endpoint to use.
===================================== ========================== =======================================================

Manager resource
----------------

The manager resource contains the following public fields:

.. rst-class:: rest-resource-table

===================================== ========================== =======================================================
Field                                 Type                       Description
===================================== ========================== =======================================================
id                                    integer                    Internal ID of the user in pretix
email                                 string                     The manager's email address, must be an existing user's email address
===================================== ========================== =======================================================

Rule resource
-------------
The rule resource contains the following public fields:

.. rst-class:: rest-resource-table

===================================== ========================== =======================================================
Field                                 Type                       Description
===================================== ========================== =======================================================
id                                    integer                    Internal ID in pretix
available                             boolean                    Will the resource be available in the generated availabilities?
start                                 datetime                   The rule's start date
end                                   datetime                   The rule's end date (or ``null``)
weekdays                              list of integers           The list of weekdays this rule should work for.  0-indexed, starting with Monday.  Requires at least one item.
timezone                              string                     Timezone to execute the rule in
starttime                             time                       The start time of day for generated availabilities
endtime                               time                       The end time of day for generated availabilities
reason                                string                     A human-readable comment (or ``null``)
===================================== ========================== =======================================================


Shift resource
--------------
The shift resource contains the following public fields:

.. rst-class:: rest-resource-table

===================================== ========================== =======================================================
Field                                 Type                       Description
===================================== ========================== =======================================================
id                                    integer                    Internal ID in pretix
available                             boolean                    Will the resource be available during this shift?
start                                 datetime                   The shift's start time
end                                   datetime                   The shift's end time
timezone                              string                     Timezone the shift is defined in
reason                                string                     A human-readable comment (or ``null``)
===================================== ========================== =======================================================

Planning resource
-----------------

The planning resource contains the following public fields:

.. rst-class:: rest-resource-table

===================================== ========================== =======================================================
Field                                 Type                       Description
===================================== ========================== =======================================================
id                                    integer                    Internal ID in pretix
resource                              integer                    Internal ID in pretix for the planning's resource (read-only)
subevent                              integer                    Internal ID in pretix for the planning's subevent (read-only)
status                                string                     Status for the planning, can be one of ``requested``, ``confirmed``, ``completed``, ``canceled``, or ``denied``.  Only ``confirmed``, ``canceled``, or ``denied`` can be set.
created_at                            datetime                   When the Planning was created (read-only)
cost                                  decimal (string)           How much the resource for this planning costs, in the event's currency (or ``null``)
paid                                  boolean                    Whether the resource has been paid for this planning
invoiced                              boolean                    Should this planning be invoiced?
===================================== ========================== =======================================================

Resource type endpoints
-----------------------

.. http:get:: /api/v1/organizers/(organizer)/resourcetypes/

   Returns a list of all resource types for an organizer.

   **Example request**:

   .. sourcecode:: http

      GET /api/v1/organizers/bigevents/resourcetypes/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "count": 1,
        "next": null,
        "previous": null,
        "results": [
          {
            "id": 1,
            "name": {
              "en": "My Type"
            },
            "name_plural": {
              "en": "My Types"
            },
            "slug": "my-type",
            "canceled_email_subject": {
              "en": "Canceled subject"
            },
            "canceled_email_template": {
              "en": "To whom it may concern…"
            },
            "confirmation_email_subject": {
              "en": "Confirmation subject"
            },
            "confirmation_email_template": {
              "en": "To whom it may concern…"
            },
            "confirmation_pending_email_subject": {
              "en": "Pending subject"
            },
            "confirmation_pending_email_template": {
              "en": "To whom it may concern…"
            },
            "subevent_moved_email_subject": {
              "en": "Subevent moved subject"
            },
            "subevent_moved_email_template": {
              "en": "To whom it may concern…"
            },
            "is_human": false
          }
        ]
      }

   :query page: The page number in case of a multi-page result set, default is 1
   :param organizer: The ``slug`` field of a valid organizer
   :statuscode 200: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.

.. http:post:: /api/v1/organizers/(organizer)/resourcetypes/

   Create a resource type for an organizer.

   **Example request**:

   .. sourcecode:: http

      POST /api/v1/organizers/bigevents/resourcetypes/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

      {
        "name": {
          "en": "My Type"
        },
        "name_plural": {
          "en": "My Types"
        },
        "slug": "my-type",
        "canceled_email_subject": {
          "en": "Canceled subject"
        },
        "canceled_email_template": {
          "en": "To whom it may concern…"
        },
        "confirmation_email_subject": {
          "en": "Confirmation subject"
        },
        "confirmation_email_template": {
          "en": "To whom it may concern…"
        },
        "confirmation_pending_email_subject": {
          "en": "Pending subject"
        },
        "confirmation_pending_email_template": {
          "en": "To whom it may concern…"
        },
        "subevent_moved_email_subject": {
          "en": "Subevent moved subject"
        },
        "subevent_moved_email_template": {
          "en": "To whom it may concern…"
        },
        "is_human": false
      }


   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 201 Created
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "name": {
          "en": "My Type"
        },
        "name_plural": {
          "en": "My Types"
        },
        "slug": "my-type",
        "canceled_email_subject": {
          "en": "Canceled subject"
        },
        "canceled_email_template": {
          "en": "To whom it may concern…"
        },
        "confirmation_email_subject": {
          "en": "Confirmation subject"
        },
        "confirmation_email_template": {
          "en": "To whom it may concern…"
        },
        "confirmation_pending_email_subject": {
          "en": "Pending subject"
        },
        "confirmation_pending_email_template": {
          "en": "To whom it may concern…"
        },
        "subevent_moved_email_subject": {
          "en": "Subevent moved subject"
        },
        "subevent_moved_email_template": {
          "en": "To whom it may concern…"
        },
        "is_human": false
      }

   :param organizer: The ``slug`` field of a valid organizer
   :statuscode 201: no error
   :statuscode 400: The type could not be created due to invalid submitted data.
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.

.. http:get:: /api/v1/organizers/(organizer)/resourcetypes/(id)/

   Returns information on one resource type, identified by its ID.

   **Example request**:

   .. sourcecode:: http

      GET /api/v1/organizers/bigevents/resourcetypes/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "name": {
          "en": "My Type"
        },
        "name_plural": {
          "en": "My Types"
        },
        "slug": "my-type",
        "canceled_email_subject": {
          "en": "Canceled subject"
        },
        "canceled_email_template": {
          "en": "To whom it may concern…"
        },
        "confirmation_email_subject": {
          "en": "Confirmation subject"
        },
        "confirmation_email_template": {
          "en": "To whom it may concern…"
        },
        "confirmation_pending_email_subject": {
          "en": "Pending subject"
        },
        "confirmation_pending_email_template": {
          "en": "To whom it may concern…"
        },
        "subevent_moved_email_subject": {
          "en": "Subevent moved subject"
        },
        "subevent_moved_email_template": {
          "en": "To whom it may concern…"
        },
        "is_human": false
      }

   :param organizer: The ``slug`` field of the organizer to fetch
   :param id: The ``id`` field of the resource type to fetch
   :statuscode 200: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource type does not exist

.. http:patch:: /api/v1/organizers/(organizer)/resourcetypes/(id)/

   Update a resource type. You can also use ``PUT`` instead of ``PATCH``. With ``PUT``, you have to provide all
   fields of the type, other fields will be reset to default. With ``PATCH``, you only need to provide the fields
   that you want to change.

   **Example request**:

   .. sourcecode:: http

      PATCH /api/v1/organizers/bigevents/resourcetypes/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json
      Content-Length: 34

      {
        "name": {
          "en": "New Name"
        }
      }

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "name": {
          "en": "New Name"
        },
        "name_plural": {
          "en": "My Types"
        },
        "slug": "my-type",
        "canceled_email_subject": {
          "en": "Canceled subject"
        },
        "canceled_email_template": {
          "en": "To whom it may concern…"
        },
        "confirmation_email_subject": {
          "en": "Confirmation subject"
        },
        "confirmation_email_template": {
          "en": "To whom it may concern…"
        },
        "confirmation_pending_email_subject": {
          "en": "Pending subject"
        },
        "confirmation_pending_email_template": {
          "en": "To whom it may concern…"
        },
        "subevent_moved_email_subject": {
          "en": "Subevent moved subject"
        },
        "subevent_moved_email_template": {
          "en": "To whom it may concern…"
        },
        "is_human": false
      }

   :param organizer: The ``slug`` field of a valid organizer
   :param id: The ``id`` field of the resource type to update
   :statuscode 200: no error
   :statuscode 400: The type could not be modified due to invalid submitted data.
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource type does not exist

.. http:delete:: /api/v1/organizers/(organizer)/resourcetypes/(id)/

   Delete a type. Only possible if there are no resources of this type.

   **Example request**:

   .. sourcecode:: http

      DELETE /api/v1/organizers/bigevents/resourcetypes/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 204 No Content
      Vary: Accept
      Content-Type: application/json

   :param organizer: The ``slug`` field of a valid organizer
   :param id: The ``id`` field of the type to delete
   :statuscode 204: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it **or** the type still has resources attached to it.
   :statuscode 404: The requested resource type does not exist

Property endpoints
------------------

.. http:get:: /api/v1/organizers/(organizer)/resourcetypes/(resource_type)/properties/

   Returns a list of all properties for a resource type.

   **Example request**:

   .. sourcecode:: http

      GET /api/v1/organizers/bigevents/resourcetypes/1/properties/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "count": 1,
        "next": null,
        "previous": null,
        "results": [
          {
            "id": 1,
            "name": "My Property"
          }
        ]
      }

   :query page: The page number in case of a multi-page result set, default is 1
   :param organizer: The ``slug`` field of a valid organizer
   :param resource_type: The ``id`` field of a valid resource type
   :statuscode 200: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested type does not exist

.. http:post:: /api/v1/organizers/(organizer)/resourcetypes/(resource_type)/properties/

   Create a property for a resource type.

   **Example request**:

   .. sourcecode:: http

      POST /api/v1/organizers/bigevents/resourcetypes/1/properties/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

      {
        "name": "My Property"
      }


   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 201 Created
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "name": "My Property"
      }

   :param organizer: The ``slug`` field of a valid organizer
   :param resource_type: The ``id`` field of a valid resource type
   :statuscode 201: no error
   :statuscode 400: The property could not be created due to invalid submitted data.
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested type does not exist

.. http:get:: /api/v1/organizers/(organizer)/resourcetypes/(resource_type)/properties/(id)/

   Returns information on one property, identified by its ID.

   **Example request**:

   .. sourcecode:: http

      GET /api/v1/organizers/bigevents/resourcetypes/1/properties/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "name": "My Property"
      }

   :param organizer: The ``slug`` field of the organizer to fetch
   :param resource_type: The ``id`` field of a valid resource type
   :param id: The ``id`` field of the property to fetch
   :statuscode 200: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested type or property does not exist

.. http:patch:: /api/v1/organizers/(organizer)/resourcetypes/(resource_type)/properties/(id)/

   Update a property. You can also use ``PUT`` instead of ``PATCH``. With ``PUT``, you have to provide all fields of
   the property, other fields will be reset to default. With ``PATCH``, you only need to provide the fields that you
   want to change.

   **Example request**:

   .. sourcecode:: http

      PATCH /api/v1/organizers/bigevents/resourcetypes/1/properties/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json
      Content-Length: 34

      {
        "name": "New Property"
      }

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "name": "New Property"
      }

   :param organizer: The ``slug`` field of a valid organizer
   :param resource_type: The ``id`` field of a valid resource type
   :param id: The ``id`` field of the property to update
   :statuscode 200: no error
   :statuscode 400: The property could not be modified due to invalid submitted data.
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested type or property does not exist

.. http:delete:: /api/v1/organizers/(organizer)/resourcetypes/(resource_type)/properties/(id)/

   Delete a property.
   Its values will also be deleted, and removed from any resources using them.
   This action is not allowed when any requirement uses any of a property's values.

   **Example request**:

   .. sourcecode:: http

      DELETE /api/v1/organizers/bigevents/resourcetypes/1/properties/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 204 No Content
      Vary: Accept
      Content-Type: application/json

   :param organizer: The ``slug`` field of a valid organizer
   :param resource_type: The ``id`` field of a valid resource type
   :param id: The ``id`` field of the property to delete
   :statuscode 204: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it **or** the property has values linked to a requirement.
   :statuscode 404: The requested type or property does not exist

Property value endpoints
------------------------

.. http:get:: /api/v1/organizers/(organizer)/resourcetypes/(resource_type)/properties/(property)/values/

   Returns a list of all values for a property and an organizer.

   **Example request**:

   .. sourcecode:: http

      GET /api/v1/organizers/bigevents/resourcetypes/1/properties/1/values/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "count": 1,
        "next": null,
        "previous": null,
        "results": [
          {
            "id": 1,
            "value": "My Value"
          }
        ]
      }

   :query page: The page number in case of a multi-page result set, default is 1
   :param organizer: The ``slug`` field of a valid organizer
   :param resource_type: The ``id`` field of a valid resource type
   :param property: The ``id`` field of a valid property
   :statuscode 200: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested type or property does not exist

.. http:post:: /api/v1/organizers/(organizer)/resourcetypes/(resource_type)/properties/(property)/values/

   Create a value for a property.

   **Example request**:

   .. sourcecode:: http

      POST /api/v1/organizers/bigevents/resourcetypes/1/properties/1/values/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

      {
        "value": "My Value"
      }


   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 201 Created
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "value": "My Value"
      }

   :param organizer: The ``slug`` field of a valid organizer
   :param resource_type: The ``id`` field of a valid resource type
   :param property: The ``id`` field of a valid property
   :statuscode 201: no error
   :statuscode 400: The value could not be created due to invalid submitted data.
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested type or property does not exist

.. http:get:: /api/v1/organizers/(organizer)/resourcetypes/(resource_type)/properties/(property)/values/(id)/

   Returns information on one value, identified by its ID.

   **Example request**:

   .. sourcecode:: http

      GET /api/v1/organizers/bigevents/resourcetypes/1/properties/1/values/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "value": "My Value"
      }

   :param organizer: The ``slug`` field of the organizer to fetch
   :param resource_type: The ``id`` field of a valid resource type
   :param property: The ``id`` field of a valid property
   :param id: The ``id`` field of the value to fetch
   :statuscode 200: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested type, property, or value does not exist

.. http:patch:: /api/v1/organizers/(organizer)/resourcetypes/(resource_type)/properties/(property)/values/(id)/

   Update a value. You can also use ``PUT`` instead of ``PATCH``. With ``PUT``, you have to provide all fields of
   the value, other fields will be reset to default. With ``PATCH``, you only need to provide the fields that you
   want to change.

   **Example request**:

   .. sourcecode:: http

      PATCH /api/v1/organizers/bigevents/resourcetypes/1/properties/1/values/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json
      Content-Length: 34

      {
        "value": "New Value"
      }

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "value": "New Value"
      }

   :param organizer: The ``slug`` field of a valid organizer
   :param resource_type: The ``id`` field of a valid resource type
   :param property: The ``id`` field of a valid property
   :param id: The ``id`` field of the value to update
   :statuscode 200: no error
   :statuscode 400: The value could not be modified due to invalid submitted data.
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested type, property, or value does not exist

.. http:delete:: /api/v1/organizers/(organizer)/resourcetypes/(resource_type)/properties/(property)/values/(id)/

   Delete a value. Only possible if it is not satisfying a requirement.

   **Example request**:

   .. sourcecode:: http

      DELETE /api/v1/organizers/bigevents/resourcetypes/1/properties/1/values/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 204 No Content
      Vary: Accept
      Content-Type: application/json

   :param organizer: The ``slug`` field of a valid organizer
   :param resource_type: The ``id`` field of a valid resource type
   :param property: The ``id`` field of a valid property
   :param id: The ``id`` field of the value to delete
   :statuscode 204: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it **or** the value is linked to a requirement.
   :statuscode 404: The requested type, property, or value does not exist

Resource endpoints
------------------

.. http:get:: /api/v1/organizers/(organizer)/resources/

   Returns a list of all resources for an organizer.

   **Example request**:

   .. sourcecode:: http

      GET /api/v1/organizers/bigevents/resources/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "count": 1,
        "next": null,
        "previous": null,
        "results": [
          {
            "id": 1,
            "type": 5,
            "property_values": [
              {"id": 2, "property": 1, "value": "Value 1"},
              {"id": 3, "property": 1, "value": "Value 2"},
              {"id": 4, "property": 1, "value": "Value 3"}
            ],
            "name": "My Resource",
            "locale": "en",
            "active": true,
            "phone": null,
            "address": "",
            "confirmation_required": false,
            "can_invoice": false,
            "external_identifier": null
          }
        ]
      }

   :query page: The page number in case of a multi-page result set, default is 1
   :query type: Only return resources for types with the given ID
   :query active: Filter to active **or** inactive resources
   :query external_identifier: Only return resources with the given external_identifier
   :param organizer: The ``slug`` field of a valid organizer
   :statuscode 200: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.

.. http:post:: /api/v1/organizers/(organizer)/resources/

   Create a resource for an organizer.

   **Example request**:

   .. sourcecode:: http

      POST /api/v1/organizers/bigevents/resources/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

      {
        "type": 5,
        "property_values": [
          {"id": 2, "property": 1, "value": "Value 1"},
          {"id": 3, "property": 1, "value": "Value 2"},
          {"id": 4, "property": 1, "value": "Value 3"}
        ],
        "name": "My Resource",
        "locale": "en",
        "active": true,
        "phone": null,
        "address": "",
        "confirmation_required": false,
        "can_invoice": false,
        "external_identifier": null
      }


   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 201 Created
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "type": 5,
        "property_values": [
          {"id": 2, "property": 1, "value": "Value 1"},
          {"id": 3, "property": 1, "value": "Value 2"},
          {"id": 4, "property": 1, "value": "Value 3"}
        ],
        "name": "My Resource",
        "locale": "en",
        "active": true,
        "phone": null,
        "address": "",
        "confirmation_required": false,
        "can_invoice": false,
        "external_identifier": null
      }

   :param organizer: The ``slug`` field of a valid organizer
   :statuscode 201: no error
   :statuscode 400: The resource could not be created due to invalid submitted data.
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.

.. http:get:: /api/v1/organizers/(organizer)/resources/(id)/

   Returns information on one resource, identified by its ID.

   **Example request**:

   .. sourcecode:: http

      GET /api/v1/organizers/bigevents/resources/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "type": 5,
        "property_values": [
          {"id": 2, "property": 1, "value": "Value 1"},
          {"id": 3, "property": 1, "value": "Value 2"},
          {"id": 4, "property": 1, "value": "Value 3"}
        ],
        "name": "My Resource",
        "locale": "en",
        "active": true,
        "phone": null,
        "address": "",
        "confirmation_required": false,
        "can_invoice": false,
        "external_identifier": null
      }

   :param organizer: The ``slug`` field of the organizer to fetch
   :param id: The ``id`` field of the resource to fetch
   :statuscode 200: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource does not exist

.. http:patch:: /api/v1/organizers/(organizer)/resources/(id)/

   Update a resource. You can also use ``PUT`` instead of ``PATCH``. With ``PUT``, you have to provide all fields of
   the resource, other fields will be reset to default. With ``PATCH``, you only need to provide the fields that you
   want to change.

   **Example request**:

   .. sourcecode:: http

      PATCH /api/v1/organizers/bigevents/resources/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json
      Content-Length: 34

      {
        "name": "New Resource"
      }

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "type": 5,
        "property_values": [
          {"id": 2, "property": 1, "value": "Value 1"},
          {"id": 3, "property": 1, "value": "Value 2"},
          {"id": 4, "property": 1, "value": "Value 3"}
        ],
        "name": "New Resource",
        "locale": "en",
        "active": true,
        "phone": null,
        "address": "",
        "confirmation_required": false,
        "can_invoice": false,
        "external_identifier": null
      }

   :param organizer: The ``slug`` field of a valid organizer
   :param id: The ``id`` field of the resource to update
   :statuscode 200: no error
   :statuscode 400: The resource could not be modified due to invalid submitted data.
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource does not exist

.. http:delete:: /api/v1/organizers/(organizer)/resources/(id)/

   Delete a resource.  A resource with plannings will be marked inactive instead.

   **Example request**:

   .. sourcecode:: http

      DELETE /api/v1/organizers/bigevents/resources/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 204 No Content
      Vary: Accept
      Content-Type: application/json

   :param organizer: The ``slug`` field of a valid organizer
   :param id: The ``id`` field of the resource to delete
   :statuscode 204: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource does not exist

Invite endpoints
----------------

.. http:get:: /api/v1/organizers/(organizer)/resources/(resource)/invites/

   Returns a list of all invites for a resource.

   **Example request**:

   .. sourcecode:: http

      GET /api/v1/organizers/bigevents/resources/7/invites/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "count": 1,
        "next": null,
        "previous": null,
        "results": [
          {
            "id": 1,
            "email": "mark@example.org"
          }
        ]
      }

   :query page: The page number in case of a multi-page result set, default is 1
   :param organizer: The ``slug`` field of a valid organizer
   :param resource: The ``id`` field of a valid resource
   :statuscode 200: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource does not exist

.. http:post:: /api/v1/organizers/(organizer)/resources/(resource)/invites/

   Create an invite to manage a resource.
   If the resource has ``type.is_human`` set then an existing manager **or** invite will be removed by this operation.

   **Example request**:

   .. sourcecode:: http

      POST /api/v1/organizers/bigevents/resources/7/invites/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

      {
        "email": "mark@example.org"
      }


   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 201 Created
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "email": "mark@example.org"
      }

   :param organizer: The ``slug`` field of a valid organizer
   :param resource: The ``id`` field of a valid resource
   :statuscode 201: no error
   :statuscode 303: The email belongs to an existing user, the Location header will contain managers endpoint to use instead of this one.
   :statuscode 400: The invite could not be created due to invalid submitted data.
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource does not exist

.. http:get:: /api/v1/organizers/(organizer)/resources/(resource)/invites/(id)/

   Returns information on one invite, identified by its ID.

   **Example request**:

   .. sourcecode:: http

      GET /api/v1/organizers/bigevents/resources/7/invites/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "email": "mark@example.org"
      }

   :param organizer: The ``slug`` field of the organizer to fetch
   :param resource: The ``id`` field of a valid resource
   :param id: The ``id`` field of the invite to fetch
   :statuscode 200: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource or invite does not exist

.. http:delete:: /api/v1/organizers/(organizer)/resources/(resource)/invites/(id)/

   Delete an invite.

   **Example request**:

   .. sourcecode:: http

      DELETE /api/v1/organizers/bigevents/resources/7/invites/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 204 No Content
      Vary: Accept
      Content-Type: application/json

   :param organizer: The ``slug`` field of a valid organizer
   :param resource: The ``id`` field of a valid resource
   :param id: The ``id`` field of the invite to delete
   :statuscode 204: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource or invite does not exist

.. http:post:: /api/v1/organizers/(organizer)/resources/(resource)/invites/(id)/resend/

   Resend the invitation email for an invite.

   **Example request**:

   .. sourcecode:: http

      POST /api/v1/organizers/bigevents/resources/7/invites/1/resend/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "status": "Invite resent"
      }

   :param organizer: The ``slug`` field of a valid organizer
   :param resource: The ``id`` field of a valid resource
   :param id: The ``id`` field of the invite to resend the invitation email to
   :statuscode 200: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource or invite does not exist

Manager endpoints
-----------------

.. http:get:: /api/v1/organizers/(organizer)/resources/(resource)/managers/

   Returns a list of all managers for a resource.

   **Example request**:

   .. sourcecode:: http

      GET /api/v1/organizers/bigevents/resources/7/managers/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "count": 1,
        "next": null,
        "previous": null,
        "results": [
          {
            "id": 1,
            "email": "mark@example.org"
          }
        ]
      }

   :query page: The page number in case of a multi-page result set, default is 1
   :param organizer: The ``slug`` field of a valid organizer
   :param resource: The ``id`` field of a valid resource
   :statuscode 200: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource does not exist

.. http:post:: /api/v1/organizers/(organizer)/resources/(resource)/managers/

   Set the manager for this resource.
   If the resource has ``type.is_human`` set then an existing manager **or** invite will be removed by this operation.

   **Example request**:

   .. sourcecode:: http

      POST /api/v1/organizers/bigevents/resources/7/managers/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

      {
        "email": "mark@example.org"
      }


   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 201 Created
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "email": "mark@example.org"
      }

   :param organizer: The ``slug`` field of a valid organizer
   :param resource: The ``id`` field of a valid resource
   :statuscode 201: no error
   :statuscode 400: The manager could not be set due to invalid submitted data.
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource does not exist

.. http:get:: /api/v1/organizers/(organizer)/resources/(resource)/managers/(id)/

   Returns information on one manager, identified by its ID.

   **Example request**:

   .. sourcecode:: http

      GET /api/v1/organizers/bigevents/resources/7/managers/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "email": "mark@example.org"
      }

   :param organizer: The ``slug`` field of the organizer to fetch
   :param resource: The ``id`` field of a valid resource
   :param id: The ``id`` field of the manager to fetch
   :statuscode 200: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource or manager does not exist

.. http:delete:: /api/v1/organizers/(organizer)/resources/(resource)/managers/(id)/

   Remove a manager from the resource.

   **Example request**:

   .. sourcecode:: http

      DELETE /api/v1/organizers/bigevents/resources/7/managers/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 204 No Content
      Vary: Accept
      Content-Type: application/json

   :param organizer: The ``slug`` field of a valid organizer
   :param resource: The ``id`` field of a valid resource
   :param id: The ``id`` field of the manager to remove
   :statuscode 204: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource or manager does not exist

Availability rule endpoints
---------------------------

.. http:get:: /api/v1/organizers/(organizer)/resources/(resource)/rules/

   Returns a list of all rules for a resource.

   **Example request**:

   .. sourcecode:: http

      GET /api/v1/organizers/bigevents/resources/7/rules/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "count": 1,
        "next": null,
        "previous": null,
        "results": [
          {
            "id": 1,
            "available": true,
            "reason": null,
            "start": "2026-03-01T09:00:00Z",
            "end": null,
            "weekdays": [0, 1, 2],
            "timezone": "Europe/Berlin",
            "starttime": "09:00:00",
            "endtime": "17:00:00"
          }
        ]
      }

   :query page: The page number in case of a multi-page result set, default is 1
   :param organizer: The ``slug`` field of a valid organizer
   :param resource: The ``id`` field of a valid resource
   :statuscode 200: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource does not exist

.. http:post:: /api/v1/organizers/(organizer)/resources/(resource)/rules/

   Create a rule for the resource's availability.

   **Example request**:

   .. sourcecode:: http

      POST /api/v1/organizers/bigevents/resources/7/rules/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

      {
        "available": true,
        "start": "2026-03-01T09:00:00Z",
        "end": null,
        "reason": null,
        "weekdays": [0, 1, 2],
        "timezone": "Europe/Berlin",
        "starttime": "09:00:00",
        "endtime": "17:00:00"
      }


   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 201 Created
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "available": true,
        "start": "2026-03-01T09:00:00Z",
        "end": null,
        "reason": null,
        "weekdays": [0, 1, 2],
        "timezone": "Europe/Berlin",
        "starttime": "09:00:00",
        "endtime": "17:00:00"
      }

   :param organizer: The ``slug`` field of a valid organizer
   :param resource: The ``id`` field of a valid resource
   :statuscode 201: no error
   :statuscode 400: The rule could not be created due to invalid submitted data.
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource does not exist

.. http:get:: /api/v1/organizers/(organizer)/resources/(resource)/rules/(id)/

   Returns information on one rule, identified by its ID.

   **Example request**:

   .. sourcecode:: http

      GET /api/v1/organizers/bigevents/resources/7/rules/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "available": true,
        "start": "2026-03-01T09:00:00Z",
        "end": null,
        "reason": null,
        "weekdays": [0, 1, 2],
        "timezone": "Europe/Berlin",
        "starttime": "09:00:00",
        "endtime": "17:00:00"
      }

   :param organizer: The ``slug`` field of the organizer to fetch
   :param resource: The ``id`` field of a valid resource
   :param id: The ``id`` field of the rule to fetch
   :statuscode 200: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource or rule does not exist

.. http:patch:: /api/v1/organizers/(organizer)/resources/(resource)/rules/(id)/

   Update a rule. You can also use ``PUT`` instead of ``PATCH``. With ``PUT``, you have to provide all fields of
   the rule, other fields will be reset to default. With ``PATCH``, you only need to provide the fields that you
   want to change.

   **Example request**:

   .. sourcecode:: http

      PATCH /api/v1/organizers/bigevents/resources/7/rules/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json
      Content-Length: 34

      {
        "available": false
      }

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "available": false,
        "start": "2026-03-01T09:00:00Z",
        "end": null,
        "reason": null,
        "weekdays": [0, 1, 2],
        "timezone": "Europe/Berlin",
        "starttime": "09:00:00",
        "endtime": "17:00:00"
      }

   :param organizer: The ``slug`` field of a valid organizer
   :param resource: The ``id`` field of a valid resource
   :param id: The ``id`` field of the rule to update
   :statuscode 200: no error
   :statuscode 400: The rule could not be modified due to invalid submitted data.
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource or rule does not exist

.. http:delete:: /api/v1/organizers/(organizer)/resources/(resource)/rules/(id)/

   Delete a rule.

   **Example request**:

   .. sourcecode:: http

      DELETE /api/v1/organizers/bigevents/resources/7/rules/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 204 No Content
      Vary: Accept
      Content-Type: application/json

   :param organizer: The ``slug`` field of a valid organizer
   :param resource: The ``id`` field of a valid resource
   :param id: The ``id`` field of the rule to delete
   :statuscode 204: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource or rule does not exist

Availability shift endpoints
----------------------------

.. http:get:: /api/v1/organizers/(organizer)/resources/(resource)/shifts/

   Returns a list of all shifts for a resource.

   **Example request**:

   .. sourcecode:: http

      GET /api/v1/organizers/bigevents/resources/7/shifts/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "count": 1,
        "next": null,
        "previous": null,
        "results": [
          {
            "id": 1,
            "available": true,
            "start": "2026-03-01T09:00:00Z",
            "end": "2026-03-01T17:00:00Z",
            "reason": null,
            "timezone": "Europe/Berlin"
          }
        ]
      }

   :query page: The page number in case of a multi-page result set, default is 1
   :param organizer: The ``slug`` field of a valid organizer
   :param resource: The ``id`` field of a valid resource
   :statuscode 200: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource does not exist

.. http:post:: /api/v1/organizers/(organizer)/resources/(resource)/shifts/

   Create a shift for the resource.

   **Example request**:

   .. sourcecode:: http

      POST /api/v1/organizers/bigevents/resources/7/shifts/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

      {
        "available": true,
        "start": "2026-03-01T09:00:00Z",
        "end": "2026-03-01T17:00:00Z",
        "reason": null,
        "timezone": "Europe/Berlin"
      }


   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 201 Created
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "available": true,
        "start": "2026-03-01T09:00:00Z",
        "end": "2026-03-01T17:00:00Z",
        "reason": null,
        "timezone": "Europe/Berlin"
      }

   :param organizer: The ``slug`` field of a valid organizer
   :param resource: The ``id`` field of a valid resource
   :statuscode 201: no error
   :statuscode 400: The shift could not be created due to invalid submitted data.
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource does not exist

.. http:get:: /api/v1/organizers/(organizer)/resources/(resource)/shifts/(id)/

   Returns information on one shift, identified by its ID.

   **Example request**:

   .. sourcecode:: http

      GET /api/v1/organizers/bigevents/resources/7/shifts/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "available": true,
        "start": "2026-03-01T09:00:00Z",
        "end": "2026-03-01T17:00:00Z",
        "reason": null,
        "timezone": "Europe/Berlin"
      }

   :param organizer: The ``slug`` field of the organizer to fetch
   :param resource: The ``id`` field of a valid resource
   :param id: The ``id`` field of the shift to fetch
   :statuscode 200: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource or shift does not exist

.. http:patch:: /api/v1/organizers/(organizer)/resources/(resource)/shifts/(id)/

   Update a shift. You can also use ``PUT`` instead of ``PATCH``. With ``PUT``, you have to provide all fields of
   the shift, other fields will be reset to default. With ``PATCH``, you only need to provide the fields that you
   want to change.

   **Example request**:

   .. sourcecode:: http

      PATCH /api/v1/organizers/bigevents/resources/7/shifts/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json
      Content-Length: 34

      {
        "available": false
      }

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "available": false,
        "start": "2026-03-01T09:00:00Z",
        "end": "2026-03-01T17:00:00Z",
        "reason": null,
        "timezone": "Europe/Berlin"
      }

   :param organizer: The ``slug`` field of a valid organizer
   :param resource: The ``id`` field of a valid resource
   :param id: The ``id`` field of the shift to update
   :statuscode 200: no error
   :statuscode 400: The shift could not be modified due to invalid submitted data.
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource or shift does not exist

.. http:delete:: /api/v1/organizers/(organizer)/resources/(resource)/shifts/(id)/

   Delete a shift.

   **Example request**:

   .. sourcecode:: http

      DELETE /api/v1/organizers/bigevents/resources/7/shifts/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 204 No Content
      Vary: Accept
      Content-Type: application/json

   :param organizer: The ``slug`` field of a valid organizer
   :param resource: The ``id`` field of a valid resource
   :param id: The ``id`` field of the shift to delete
   :statuscode 204: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested resource or shift does not exist

Planning endpoints
------------------

.. http:get:: /api/v1/organizers/(organizer)/plannings/

   Returns a list of all plannings for an organizer.

   **Example request**:

   .. sourcecode:: http

      GET /api/v1/organizers/bigevents/plannings/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "count": 1,
        "next": null,
        "previous": null,
        "results": [
          {
            "id": 1,
            "resource": 4,
            "subevent": 5,
            "status": "requested",
            "invoiced": false,
            "created_at": "2026-01-01T09:00:00Z",
            "cost": "42.00",
            "paid": false
          }
        ]
      }

   :query page: The page number in case of a multi-page result set, default is 1
   :query event: Only return plannings for events with the given slug
   :query resource: Only return plannings with the given resource ID
   :query resource_type: Only return plannings for resources with the given resource type ID
   :query status: Only return plannings with the given status
   :query subevent: Only return plannings with the given subevent ID
   :param organizer: The ``slug`` field of a valid organizer
   :statuscode 200: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.

.. http:get:: /api/v1/organizers/(organizer)/plannings/(id)/

   Returns information on one planning, identified by its ID.

   **Example request**:

   .. sourcecode:: http

      GET /api/v1/organizers/bigevents/plannings/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "resource": 4,
        "subevent": 5,
        "status": "requested",
        "invoiced": false,
        "created_at": "2026-01-01T09:00:00Z",
        "cost": "42.00",
        "paid": false
      }

   :param organizer: The ``slug`` field of the organizer to fetch
   :param id: The ``id`` field of the planning to fetch
   :statuscode 200: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested planning does not exist

.. http:patch:: /api/v1/organizers/(organizer)/plannings/(id)/

   Update a planning. You can also use ``PUT`` instead of ``PATCH``. With ``PUT``, you have to provide all fields of
   the planning, other fields will be reset to default. With ``PATCH``, you only need to provide the fields that you
   want to change.

   **Example request**:

   .. sourcecode:: http

      PATCH /api/v1/organizers/bigevents/plannings/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json
      Content-Length: 34

      {
        "status": "confirmed"
      }

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 200 OK
      Vary: Accept
      Content-Type: application/json

      {
        "id": 1,
        "resource": 4,
        "subevent": 5,
        "status": "confirmed",
        "invoiced": false,
        "created_at": "2026-01-01T09:00:00Z",
        "cost": "42.00",
        "paid": false
      }

   :param organizer: The ``slug`` field of a valid organizer
   :param id: The ``id`` field of the planning to update
   :statuscode 200: no error
   :statuscode 400: The planning could not be modified due to invalid submitted data.
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested planning does not exist

.. http:delete:: /api/v1/organizers/(organizer)/plannings/(id)/

   Cancel a planning.

   **Example request**:

   .. sourcecode:: http

      DELETE /api/v1/organizers/bigevents/plannings/1/ HTTP/1.1
      Host: pretix.eu
      Accept: application/json, text/javascript
      Content-Type: application/json

   **Example response**:

   .. sourcecode:: http

      HTTP/1.1 204 No Content
      Vary: Accept
      Content-Type: application/json

   :param organizer: The ``slug`` field of a valid organizer
   :param id: The ``id`` field of the planning to cancel
   :statuscode 204: no error
   :statuscode 401: Authentication failure
   :statuscode 403: The requested organizer does not exist **or** you have no permission to view it.
   :statuscode 404: The requested planning does not exist

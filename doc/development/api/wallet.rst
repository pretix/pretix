.. highlight:: python
   :linenothreshold: 5

Writing a wallet plugin
=======================

pretix supports generating tickets as wallet passes, e.g. for Google Wallet and Apple Wallet.

Please read :ref:`pluginsetup` first, if you haven't already.

pretix' wallet architecture consists of four parts:

**Wallet Platform**
    A wallet platform describes one specific wallet provider, e.g. Google Wallet.
    It contains all the relevant properties and methods for this specific provider.

    For example if a wallet providers uses a certain file format (like .pkpass for Apple Wallet) or has an API for uploaded passes, this functionality live here.

**Pass Style**
    A pass style is describes one specific pass type the user can choose.
    It is platform-specific and contains information about which parts of the pass a user can change.

    You could for example have an "Event Ticket" and a "Transport Ticket" pass style.
    You could also have different predefined layouts for special cases, for example semantic passes.

**Wallet Preview Renderer**
    A wallet preview renderer is responsible for displaying a preview of a pass layout in the backend interface of pretix.

**Wallet Placeholder**
    A wallet placeholder describes a piece of information that could be displayed on a pass.

    This could for example be the name of the event, the cost of the specific product or the admission time.

In this document, we will walk through all of these parts and describe how to create a plugin that adds them.

Wallet platform
---------------

A wallet platform is a subclass of :py:class:`WalletPlatform <pretix.base.wallet.WalletPlatform>`.
They are registered in the :py:attr:`pretix.base.wallet.wallet_platform_registry` :ref:`registry <registries>` like this:

.. code-block:: python

    from pretix.base.wallet import WalletPlatform, wallet_platform_registry

    @wallet_platform_registry.register
    class ExamplePlatform(WalletPlatform):
        identifier = "example"
        ...

.. autoclass:: pretix.base.wallet.WalletPlatform
    :members:
    :member-order: bysource

..    #. Settings

..       Layout settings like a logo, a location or the background color.

..    #. Predefined Field Groups

..       A group of information on the pass that the user can only enable/disable, but not change.

..       Example: Allow the user to optionally show the attendee information on a pass, but not change which attendee data fields are shown.
..    #. Placeholder Field Groups

..       A group of information on the pass that the user can modify.
..       Users can select a list of fields that should be shown here if set.
..       If fields are unset, the next item in the list is displayed instead.


.. #.

.. Output registration
.. -------------------

.. The ticket output API does not make a lot of usage from signals, however, it
.. does use a signal to get a list of all available ticket outputs. Your plugin
.. should listen for this signal and return the subclass of ``pretix.base.ticketoutput.BaseTicketOutput``
.. that we'll provide in this plugin:

.. .. code-block:: python

..     from django.dispatch import receiver

..     from pretix.base.signals import register_ticket_outputs


..     @receiver(register_ticket_outputs, dispatch_uid="output_pdf")
..     def register_ticket_output(sender, **kwargs):
..         from .ticketoutput import PdfTicketOutput
..         return PdfTicketOutput


.. The output class
.. ----------------

.. .. class:: pretix.base.ticketoutput.BaseTicketOutput

..    The central object of each ticket output is the subclass of ``BaseTicketOutput``.

..    .. py:attribute:: BaseTicketOutput.event

..       The default constructor sets this property to the event we are currently
..       working for.

..    .. py:attribute:: BaseTicketOutput.settings

..       The default constructor sets this property to a ``SettingsSandbox`` object. You can
..       use this object to store settings using its ``get`` and ``set`` methods. All settings
..       you store are transparently prefixed, so you get your very own settings namespace.

..    .. autoattribute:: identifier

..       This is an abstract attribute, you **must** override this!

..    .. autoattribute:: verbose_name

..       This is an abstract attribute, you **must** override this!

..    .. autoattribute:: is_enabled

..    .. autoattribute:: multi_download_enabled

..    .. autoattribute:: settings_form_fields

..    .. automethod:: settings_content_render

..    .. automethod:: generate

..    .. automethod:: generate_order

..    .. autoattribute:: download_button_text

..    .. autoattribute:: download_button_icon

..    .. autoattribute:: multi_download_button_text

..    .. autoattribute:: long_download_button_text

..    .. autoattribute:: preview_allowed

..    .. autoattribute:: javascript_required

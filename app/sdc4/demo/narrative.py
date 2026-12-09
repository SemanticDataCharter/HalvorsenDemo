"""
The walk-through: the order as a governed record, the document as its projection.

All eleven beats run in this release: on the Order, the Order Response, the Despatch Advice, the
Receipt Advice, the Invoice, the Settlement Receipts held in settlement/, the second retailer's
order profile, the Credit Note and the Remittance Advice. Nothing is listed as what comes.
"""

BEATS = [
    {
        'number': 1,
        'title': 'The order as a record',
        'query_number': 1,
        'icon': 'bi-file-earmark-text',
        'color': 'primary',
        'narrative': (
            'The retailer generated this order as governed records of the published Business Documents '
            'models: an Order Header record, and one Order Line record a line, each naming the order by its '
            'Order ID; UBL concepts composed on the Default and ProvGov libraries, with the order workflow bound. '
            'On the way out of the retailer\'s stack the records were written as one UBL 2.3 Order document, '
            'checked against the OASIS schema; on the way in to the supplier\'s it was read back into records of '
            'the same models. The query lists every value the order\'s records carry, on whichever stack you are '
            'looking at; open a record and the Document tab shows the XML instance, byte for byte the '
            'thing the store answers from. The document is a projection of the records, not the other way '
            'round.'
        ),
        'query_label': 'Show the order',
    },
    {
        'number': 2,
        'title': 'The party is one component',
        'query_number': 2,
        'icon': 'bi-people',
        'color': 'success',
        'narrative': (
            'Buyer, seller and delivery party are the same Organization Name and address components '
            'the Default library publishes, the ones a NIEM person\'s organization and a FHIR '
            'organization compose in the other demonstrations. The query groups every party this stack\'s '
            'records name by that one component and counts the records each appears on. No mapping table '
            'says that a buyer and a seller are both organizations; the component does.'
        ),
        'query_label': 'Show the parties',
    },
    {
        'number': 3,
        'title': 'The answer, line by line',
        'query_number': 3,
        'icon': 'bi-reply',
        'color': 'info',
        'narrative': (
            'The supplier answers every order within a day, as an Order Response Header record and one Order '
            'Response Line record a line: accepted as ordered, one line cut to what is in stock, one line rejected, or one line '
            'substituted by the next product of the family. The response was written out of the supplier\'s '
            'stack as a UBL 2.3 OrderResponse and read into the retailer\'s. The query joins each response '
            'to the order it answers on the Order ID, the same component in both headers, and lists the '
            'answer to every line, one row a line: a line is a record of its own. On the retailer\'s stack the orders are generated and the responses read; '
            'on the supplier\'s it is the other way round, and the store says so.'
        ),
        'query_label': 'Show the answers',
    },
    {
        'number': 4,
        'title': 'The rule that changed',
        'query_number': 4,
        'icon': 'bi-box-seam',
        'color': 'warning',
        'narrative': (
            'The supplier ships every answered order the day before the delivery window opens, as a Despatch '
            'Advice Header record with a record for every line and every pallet: the pallets by serial shipping '
            'container code, the cases on each, and the version of the retailer\'s pack specification each pallet was packed to. The '
            'retailer replaced that specification on the first of July. The query joins each dispatch to its '
            'order on the Order ID and lists the version its pallets name beside the day it was sent; a dispatch '
            'after July packed to the January version is the non-compliant notice of the story, and the store '
            'says so from the record, with no table of versions and no reconstruction.'
        ),
        'query_label': 'Show the versions',
    },
    {
        'number': 5,
        'title': 'The identifier that expired',
        'query_number': 5,
        'icon': 'bi-upc-scan',
        'color': 'danger',
        'narrative': (
            'Each pallet is an asset with an identifier from the pool operator and the period that identifier '
            'is valid for. The record carries the period; so does the UBL 2.3 DespatchAdvice written from it, '
            'as the equipment\'s validity period, and the retailer\'s translator reads it back. Each pallet is a record '
            'of its own; the query lists every pallet of every dispatch with its identifier, the day it stops being '
            'valid, and the day the advice was sent. Where the two are the same day, the notice was sent inside the period and '
            'the goods arrive outside it. The receipt advice holds that against the day '
            'they were received.'
        ),
        'query_label': 'Show the identifiers',
    },
    {
        'number': 6,
        'title': 'The verdict, in the record',
        'query_number': 6,
        'icon': 'bi-clipboard-check',
        'color': 'dark',
        'narrative': (
            'The retailer receives each shipment the day after it was sent and checks every pallet on that day '
            'against both rules: was the identifier within its period, was the unit packed to the version in '
            'force. Each received pallet is a record holding the answers beside the facts they were judged on, the '
            'identifier, its period, the received date, the version packed to and the version in force, and a '
            'failing pallet puts the receipt advice\'s header in the OrderProblem state. Written as a UBL 2.3 '
            'ReceiptAdvice and read into the supplier\'s stack, the same records on both sides. The query lists '
            'every received pallet with its receipt, its dispatch, the day received and its two yes-or-no answers. Nobody reconstructs anything; the '
            'deduction, when it comes, has a record to be examined against.'
        ),
        'query_label': 'Show the verdicts',
    },
    {
        'number': 7,
        'title': 'The bill, for what arrived',
        'query_number': 7,
        'icon': 'bi-receipt',
        'color': 'secondary',
        'narrative': (
            'The supplier bills the day after the receipt advice arrives, for what the retailer says it received: '
            'every line at the received quantity and the confirmed price, the short and the rejected cases left '
            'off, a deposit deducted where one was paid. The invoice names the order, the dispatch advice and the '
            'receipt advice it settles, line by line, in UBL\'s own references, and goes back as a UBL 2.3 Invoice '
            'read into the retailer\'s stack. The query walks the chain from the invoice to the receipt to the '
            'dispatch to the order, and puts the amount due beside the receiver\'s conditions on the pallets: the '
            'bill and the exception it will be argued over, in one row, from records either side can produce.'
        ),
        'query_label': 'Show the bills',
    },
    {
        'number': 8,
        'title': 'The verdict, settled',
        'query_number': 8,
        'icon': 'bi-patch-check',
        'color': 'success',
        'narrative': (
            'Each receipt advice in the OrderProblem state was settled, once, against the issuer: the deduction '
            'notice as the condition (the invoice, three percent, the pallets and the rule each failed), the '
            'transition OrderProblem to OrderProcessing, the two parties named by their keys. The issuer '
            'validated the receipt advice\'s header record against the exact schema bytes, asked governance whether the transition is '
            'legal in the bound workflow, and signed a Settlement Receipt; both parties signed their triggers. '
            'One record was also asked to go straight to OrderDelivered, and the Receipt records the refusal. '
            'The Receipts are held here and verified on the Settlements page with nothing from the issuer. '
            'The settled record is a second header record of the same receipt advice, in OrderProcessing, whose '
            'provenance names the Receipt; the query pairs it with the original and its pallets\' conditions.'
        ),
        'query_label': 'Show the settled records',
    },
    {
        'number': 9,
        'title': 'Two profiles',
        'query_number': 9,
        'icon': 'bi-layers',
        'color': 'primary',
        'narrative': (
            'A second retailer, Torvale Markets, publishes its own order profile as a header model on the same '
            'components: the delivery terms narrowed to the one rule it accepts, the pack specification version '
            'and the delivery window required on every order. The requirements are assertions in the model\'s '
            'schema, not a rule set beside it. Torvale orders monthly; the supplier\'s translator reads each order '
            'into a Torvale Order Header record and Order Line records, beside Kestrel\'s under the Order Header. '
            'The query lists every order in this stack by the header model that governs it, with the terms and the requirements each carries. The '
            'Profiles page puts one order of each retailer under both models and names what each refuses; the '
            'Settlements page shows a Receipt naming the Torvale Order Header, so the verdict says which profile governed.'
        ),
        'query_label': 'Show the orders by profile',
    },
    {
        'number': 10,
        'title': 'The deduction, credited',
        'query_number': 10,
        'icon': 'bi-arrow-counterclockwise',
        'color': 'success',
        'narrative': (
            'The deduction was agreed on a Settlement Receipt; now the supplier credits it. For every receipt advice '
            'whose transition a Receipt permitted, the billing system issues a credit note against the invoice: three '
            'percent of what was payable, one line, the discrepancy response naming the invoice and the receipt advice '
            'with what the receiver found on each pallet, in the receiver\'s own words. The credit note\'s provenance '
            'names the Receipt as the entity its activity used. It goes to the retailer as a UBL 2.3 CreditNote and is '
            'read back into the same models; there its provenance names the document it was read from, and the settled '
            'receipt advice names the Receipt. Provenance belongs to the record, not to the document, and each stack '
            'holds its own. The query puts the bill, the credit and the Receipt that permitted it in one row, taking the '
            'Receipt from whichever record names it.'
        ),
        'query_label': 'Show the deductions credited',
    },
    {
        'number': 11,
        'title': 'The payment, stated',
        'query_number': 11,
        'icon': 'bi-cash-stack',
        'color': 'dark',
        'narrative': (
            'The retailer pays in monthly runs: every invoice due in a month, on its last day, in one remittance advice, '
            'one line an invoice, each the invoice\'s payable less the credit note issued against it. The line names '
            'both documents as billing references, and names them as what they are: the list of document kinds was '
            'revised for this document to say invoice, credit note and remittance advice, and the published models '
            'keep the list each was published with. It goes to the supplier as a UBL 2.3 RemittanceAdvice and is read '
            'back into the same models. The query lists each payment run with what it paid, the invoices it settled '
            'and the credit notes it took into account, each line a record naming the run. Order, response, dispatch, '
            'receipt, invoice, deduction, settlement, credit, payment: the chain is complete, and every link is a '
            'governed record on one set of components.'
        ),
        'query_label': 'Show the payment runs',
    },
]

#: The beats the next releases add, in the order the documents arrive.
COMING = []   # every beat runs; the plan's nine, the credit note and the remittance advice (the demo is a tutorial: one document a beat)

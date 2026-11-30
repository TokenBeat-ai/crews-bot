"""Pinned standard/short-context API reference rates, not billing charges."""
PRICING = {
    'currency': 'USD', 'checked_at': '2026-11-30',
    'source': 'https://developers.openai.com/api/docs/pricing',
    'basis': 'Standard processing, short context; noncached input priced as ordinary input. Cache-write surcharges and tool fees excluded.',
    'models': {
        'gpt-6-astra': {'name':'GPT-6 Astra','input':10,'cache':1,'output':50},
        'gpt-6.2-astra': {'name':'GPT-6.2 Astra','input':8,'cache':0.4,'output':40},
        'gpt-6.2-sol': {'name':'GPT-6.2 Sol','input':2,'cache':0.1,'output':10},
        'gpt-6.1-sol': {'name':'GPT-6.1 Sol','input':2,'cache':0.1,'output':10},
    },
}

"""Explicit analyst judgments from reading every admitted source utterance.

Flags identify semantic-review concerns, not a validated accuracy label.
Only the coffee pilot is enabled in the resolver catalog.
"""
from common import HERE, read_json, write_json

DESCRIPTIONS = '''advisor|Academic adviser; thesis role not always explicit
apartment|Description or location of the speaker's apartment
backyard|Contents of the backyard
bakery|Bakery location or description; one nested oven assertion is misattached
beekeeping suit|Suit properties; source ends with an unfinished qualification
boss|Employer or supervisor identity and description
cat|Individual cat description; identity and temporary state are mixed
cats|Properties of an unspecified member of multiple cats
city|Parser's residence slot; most values are dwelling or neighborhood descriptions
classroom|Classroom contents or atmosphere; one question addresses the assistant
coach|Coach identity or relationship
current base|Present operating base
current goal|Current desired achievement
current home|Present home or residence
current personal best|Current best race time
current specialty|Current professional specialization
current station|Present station or assignment
current vessel|Present vessel
current workshop|Present workshop location
daughter|Daughter's studies and location
dog|Dog identity and breed
family's legacy|Assessment of family legacy inside a statement of pride
favorite breed|Preferred breed; bee domain supplied by these examples
favorite cat|Preferred cat identity
favorite coffee|Preferred coffee beverage
favorite coffee shop|Preferred coffee venue
favorite coffee spot|Preferred coffee venue
favorite distance|Preferred distance; activity depends on context
favorite distance to race|Preferred racing distance
favorite distance to run|Preferred running distance, not necessarily racing
favorite dive site|Preferred dive location
favorite diving spot|Preferred dive location
favorite drink|Preferred beverage
favorite feline|Preferred feline, not necessarily a domestic cat outside these examples
favorite field site|Preferred field-research location
favorite flower|Preferred flower without purpose specified
favorite flower for the bees|Preferred flower for bees
favorite flower to grow|Preferred flower for cultivation
favorite food|Preferred food
favorite gear|Preferred equipment, potentially a collection
favorite hive|Preferred hive identity
favorite honey|Preferred honey variety
favorite meal|Preferred meal
favorite part of the job|Preferred aspect of work
favorite part of the shift|Preferred aspect of a work shift
favorite pastry to make|Preferred pastry to produce
favorite place to jog|Preferred jogging location
favorite port wine|Preferred port wine subtype
favorite route|Preferred route; driving and running both occur
favorite route for long runs|Preferred long-run route
favorite snack|Preferred snack
favorite species|Preferred biological species
favorite spot|Preferred place without purpose; includes a trench, cafe and waterfront
favorite spot for coffee|Preferred coffee venue
favorite spot in the city|Preferred location within a city
favorite spot to study|Preferred study location
favorite thing to bake|Preferred baked product
favorite time of year|Preferred season or annual period
favorite tool|Preferred individual tool
favorite training route|Preferred training route
favorite type of bee|Preferred bee type, not necessarily a breed
favorite way to relax|Preferred relaxation activity
flat in silesia|Contents of a geographically qualified residence
garden|Garden contents
gear|Properties of equipment; source quantifies most, not all
goal|Desired achievement; currentness supplied by examples
hive|Hive location
home|Home description and location
home base|Usual operating base or institution
home port|Home port of operation
job|Occupation or work activity
kitchen|Kitchen contents or condition
knees ache whenever a storm|Malformed slot from a conditional statement about knee pain
lab|Laboratory location
luthiery shop|Instrument-making workshop location
name|Name or form of address; sources include reported students' address and a second clause
oldest cat|Identity of oldest cat
oldest tabby|Identity of oldest tabby; potentially different from oldest cat
phd|Doctoral field or institution, two different relations under one key
primary research focus|Main research topic
research|Research funding source in this corpus
research focus|Research topic; primary status not explicit
rig|Truck identity or description
ship's captain|Captain description and assessment
ship's name|Ship name with an additional property clause
shop|Shop location; baker and instrument-maker premises differ by persona
specialty|Professional specialization
specific field of study|Specific academic field
studio|Studio location, use not fully specified
thesis advisor|Thesis adviser
thesis topic|Question about topic breadth incorrectly admitted as an assertion
university|University location
workshop|Workshop location'''

# Each group is reviewed as a whole. Context-dependent groups are NOT equivalence classes.
GROUPS = [
    ('coffee_venue', 'equivalent', ['favorite coffee shop', 'favorite coffee spot', 'favorite spot for coffee'], 'Explicit coffee-purpose venue expressions. Pilot only; no generic favorite spot.'),
    ('dive_location', 'equivalent', ['favorite dive site', 'favorite diving spot'], 'Both explicitly describe a preferred dive location; proposed for later catalog version.'),
    ('race_distance', 'context_dependent', ['favorite distance', 'favorite distance to race', 'favorite distance to run'], 'Running and racing can differ; generic distance needs activity context.'),
    ('academic_adviser', 'context_dependent', ['advisor', 'thesis advisor'], 'An adviser need not supervise the thesis.'),
    ('research_topics', 'context_dependent', ['primary research focus', 'research focus', 'specific field of study', 'specialty', 'current specialty'], 'Topic, field, professional specialty and main/current qualifiers are not interchangeable.'),
    ('goals', 'context_dependent', ['goal', 'current goal'], 'These examples align, but temporal scope must be retained.'),
    ('premises', 'context_dependent', ['shop', 'workshop', 'current workshop', 'luthiery shop', 'studio', 'bakery'], 'A persona may own multiple premises; shared location is not slot equivalence.'),
    ('maritime_base', 'distinct', ['current base', 'current home', 'current station', 'current vessel', 'home base', 'home port', 'home'], 'A ship can fill several roles without making those roles equivalent.'),
    ('flowers', 'distinct', ['favorite flower', 'favorite flower for the bees', 'favorite flower to grow'], 'Purpose qualifiers define different preferences even when all values are lavender.'),
    ('routes', 'context_dependent', ['favorite route', 'favorite training route', 'favorite route for long runs', 'favorite place to jog'], 'Driving, training, long runs and locations have different scopes.'),
    ('cats', 'context_dependent', ['cat', 'cats', 'favorite cat', 'favorite feline', 'oldest cat', 'oldest tabby'], 'Individual, plural, preferred, oldest and taxonomic restrictions differ.'),
    ('bee_type', 'context_dependent', ['favorite breed', 'favorite type of bee'], 'Breed requires a species context; type need not mean breed.'),
    ('equipment', 'context_dependent', ['favorite gear', 'favorite tool', 'gear'], 'Equipment collection, individual tool and non-preference properties differ.'),
    ('food', 'distinct', ['favorite food', 'favorite snack', 'favorite meal', 'favorite pastry to make', 'favorite thing to bake'], 'Eating category and making/baking preferences must not be collapsed.'),
    ('drink', 'distinct', ['favorite coffee', 'favorite drink', 'favorite port wine', 'favorite coffee shop'], 'Beverage, subcategory and venue are different attributes.'),
    ('places', 'distinct', ['favorite spot', 'favorite spot in the city', 'favorite spot to study', 'favorite dive site', 'favorite field site', 'favorite coffee shop'], 'Purpose and geographic qualifications matter; generic spot is not a coffee alias.'),
    ('outside_home', 'context_dependent', ['backyard', 'garden', 'hive', 'favorite hive'], 'Garden may overlap backyard; hive location and preferred hive remain distinct.'),
    ('work_aspects', 'distinct', ['favorite part of the job', 'favorite part of the shift'], 'Overall job preference need not equal shift preference.'),
]


def flags(key, row):
    text = row['text'].lower()
    reasons = []
    if key == 'city' and text != 'i live in katowice.':
        reasons.append('Residence phrase is not an extracted city; retains dwelling/neighborhood or extra context.')
    if text.startswith(('do you think', 'your classroom')):
        reasons.append('Question or conversational premise admitted as factual observation.')
    if key == 'knees ache whenever a storm':
        reasons.append('Regex split at embedded is loses conditional proposition structure.')
    if text.startswith('the oven in'):
        reasons.append('Embedded possessive attaches oven property to bakery.')
    if text.startswith(('one of my', 'most of my')):
        reasons.append('Quantifier or member identity is lost by substring parsing.')
    if key == 'beekeeping suit':
        reasons.append('Source qualification is truncated; cannot recover full claim.')
    if key in ('name', "ship's name"):
        reasons.append('Review reported form of address or extra clauses; value is not necessarily a clean name.')
    if key == 'phd':
        reasons.append('One slot mixes degree field and awarding institution.')
    if key == 'cat':
        reasons.append('Individual identity or temporal qualification is not represented structurally.')
    return reasons


def run():
    descriptions = dict(line.split('|', 1) for line in DESCRIPTIONS.splitlines())
    inventory = read_json(HERE / 'inventory.json')
    assert set(descriptions) == {x['key'] for x in inventory}
    annotations = []
    for item in inventory:
        key = item['key']
        groups = [g for g in GROUPS if key in g[2]]
        annotations.append({'key': key, 'description': descriptions[key],
                            'groups': [g[0] for g in groups],
                            'near_neighbors': sorted({other for g in groups for other in g[2] if other != key}),
                            'decision': 'pilot_mapping' if key in GROUPS[0][2] else 'retain_literal',
                            'rationale': 'Explicit pilot equivalence.' if key in GROUPS[0][2] else 'No approved v1 equivalence; preserve attribute distinctions.',
                            'uncertainty': 'Analyst interpretation of these utterances; no independent adjudication.',
                            'occurrence_review': [{'row': row['row'], 'concerns': flags(key, row),
                                                   'assessment': 'review_needed' if flags(key, row) else 'no_specific_issue_identified'}
                                                  for row in item['occurrences']]})
    write_json(HERE / 'annotations.json', {
        'method': 'Analyst read all 199 admitted utterances; flags are concerns, not ground-truth accuracy. Unadmitted turns are not semantically adjudicated.',
        'groups': [{'id': a, 'relation': b, 'members': c, 'rationale': d} for a, b, c, d in GROUPS],
        'keys': annotations})
    print(f'Annotated {len(annotations)} keys and {sum(len(x["occurrence_review"]) for x in annotations)} occurrences')


if __name__ == '__main__':
    run()

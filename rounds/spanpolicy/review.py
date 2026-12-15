"""Offline check of the gas controls and both reference comparisons."""
from hashlib import sha256
import json
from capture import HERE, REFS, reference, read, check, digest, parse

d=read(HERE/'capture.json')
for f, hashes in d['sources'].items():
    check(digest(HERE/f)==hashes,f)
parse(d['gas']['default'],2)
check("('copy was not charged')" in d['gas']['on'] and
      'copy::insufficient - expected panic but finished successfully.' in d['gas']['on'],'controls')
for mode,folder in REFS.items():
    expected=read(folder/'classes.json')['B']
    check(expected.keys()==d['classes'][mode].keys(),'missing profile')
    for name,entry in d['classes'][mode].items():
        check(entry=={k:expected[name][k] for k in ['sierra_sha256','casm_sha256']},name)
for (mode,sha),expect in zip(d['runs'],['default','on','on','default']*2,strict=True):
    check(mode==expect,'mode order')
    check(sha==sha256(json.dumps(reference(REFS[mode]),sort_keys=True).encode()).hexdigest(),'counter drift')
print('Two distinct gas outcomes, eight identical class pairs, 44 cases in eight runs')

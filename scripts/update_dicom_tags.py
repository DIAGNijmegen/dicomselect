# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Diagnostic Image Analysis Group, Radboud University Medical Center, Nijmegen, the Netherlands

import re
import csv
from datetime import datetime

vr_or = {
    ('OB', 'OW'): 'OW',
    ('US', 'SS'): 'SS',
    ('US', 'OW'): 'OW',
}

if __name__ == '__main__':
    # tags.csv is an unedited copy-paste of the entire table found in https://www.dicomlibrary.com/dicom/dicom-tags/
    with open('tags.csv', newline='') as f:
        reader = csv.reader(f, delimiter='\t')
        tags = list(reader)
        if tags[0][0] == 'Tag':
            tags = tags[1:]

    version = 'DICOM PS3 2023b'
    output = [
        '# SPDX-License-Identifier: Apache-2.0',
        '# Copyright 2026 Diagnostic Image Analysis Group, Radboud University Medical Center, Nijmegen, the Netherlands\n',
        '# This file is auto-generated. Do not edit manually.',
        f'# Generated on {datetime.now().isoformat()}',
        f'version = "{version}"',
        'tags_generated = {'
    ]

    for i, row in enumerate(tags, 1):
        try:
            tag, vr, name, *rest = row
            retired = rest[0] if rest else ''

            tag1, tag2 = re.search(r'\((.{4}),(.{4})\)', tag).groups()

            vrs = vr.split(' or ')
            if 'OW' in vrs:
                vr = 'OW'
            elif 'SS' in vrs:
                vr = 'SS'
            else:
                vr = vrs[0]

            output.append(f'    "{tag1}|{tag2}": ("{name}", "{vr}"),')
        except (AttributeError, KeyError, ValueError) as e:
            i = str(i).ljust(len(str(len(tags))))
            print(f'{e}: line {i}: {row}')

    output.append('}\n')

    with open('../dicomselect/readers/dicom/tags_generated.py', 'w') as f:
        f.write('\n'.join(output))

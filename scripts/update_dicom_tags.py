import re
from datetime import datetime

vr_or = {
    ('OB', 'OW'): 'OW',
    ('US', 'SS'): 'SS',
    ('US', 'OW'): 'OW',
}

if __name__ == '__main__':
    # tags.csv is a unedited copy-paste of the entire table found in https://www.dicomlibrary.com/dicom/dicom-tags/
    with open('tags.csv') as f:
        tags = f.readlines()

    version = 'DICOM PS3.6 version 2013c'
    output = [f'# Generated on {datetime.now().isoformat()}', f'version = "{version}"', 'tags_generated = {']
    for i, line in enumerate(tags, 1):
        try:
            if re.search('Retired', line):
                continue

            # (0014,2222)	ST	Transform Description -> 0014, 2222, ST, Transform Description
            r = re.search(r'\((.{4}),(.{4})\)\t([A-Z]{2})\t(.+)\t', line)
            if r:
                tag1, tag2, vr, name = r.groups()
            else:
                # (50xx,3000)	OB or OW	Curve Data	Retired -> 50xx, 3000, OW, Curve Data
                r = re.search(r'\((.{4}),(.{4})\)\t([A-Z]{2}) or ([A-Z]{2})\t(.+)\t', line)
                tag1, tag2, vr1, vr2, name = r.groups()
                vr = vr_or[(vr1, vr2)]

            output.append(f'    "{tag1}|{tag2}": ("{name}", "{vr}"),')
        except (AttributeError, KeyError) as e:
            i = str(i).ljust(len(str(len(tags))))
            line = line.replace('\n', '')
            print(f'line {i}: {line}')
    output.append('}\n')

    with open('../dicomselect/tags_generated.py', 'w') as f:
        f.write('\n'.join(output))

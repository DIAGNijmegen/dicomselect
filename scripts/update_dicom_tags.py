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
    tags[-1] += '\t\n'

    version = 'DICOM PS3 2023b'
    output = [f'# Generated on {datetime.now().isoformat()}', f'version = "{version}"', 'tags_generated = {']
    for i, line in enumerate(tags, 1):
        try:
            tag, vr, name, retired = re.search(r'(.*)\t(.*)\t(.*)\t(Retired)?', line).groups()
            tag1, tag2 = re.search(r'\((.{4}),(.{4})\)', tag).groups()

            vrs = vr.split(' or ')
            if 'OW' in vrs:
                vr = 'OW'
            elif 'SS' in vrs:
                vr = 'SS'
            else:
                vr = vrs[0]

            output.append(f'    "{tag1}|{tag2}": ("{name}", "{vr}"),')
        except (AttributeError, KeyError) as e:
            i = str(i).ljust(len(str(len(tags))))
            line = line.replace('\n', '')
            print(f'{e}: line {i}: {line}')
    output.append('}\n')

    with open('../dicomselect/readers/dicom/tags_generated.py', 'w') as f:
        f.write('\n'.join(output))

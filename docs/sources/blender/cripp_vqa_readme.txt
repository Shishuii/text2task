Source: https://raw.githubusercontent.com/maitreyapatel/cripp-vqa/HEAD/README.md
Fetched: 2026-12-06 with vtf.agents.tools.fetch_source


# CRIPP-VQA: Counterfactual Reasoning about Implicit Physical Properties via Video Question Answering
This repository contains the codebase for the EMNLP'22 main conference long paper => CRIPP-VQA: Counterfactual Reasoning about Implicit Physical Properties via Video Question Answering

[Demo](https://maitreyapatel.com/CRIPP-VQA/) | [Arxiv](https://arxiv.org/abs/2211.03779/) | [Dataset](https://maitreyapatel.com/CRIPP-VQA/#dataset) 

 
 
 
 

## Dataset preparation
* Download the annotations and question-answer pair files from [dataset link](https://maitreyapatel.com/CRIPP-VQA/#dataset).
* Follow the instructions from [datasets.md](dataset/datasets.md) to generate the video instances from the annotations. 
* Alternatively, download the per-processed Mask-RCNN based features from  [feature link](https://maitreyapatel.com/CRIPP-VQA/#dataset).

## Aloe*+BERT Model
The Aloe*+BERT is PyTorch version of the modified baseline Aloe from [Ding et. al.](https://openreview.net/forum?id=lHmhW2zmVN)

* Please refer to the [modeling.md](Aloe-star/README.md) for the instructions on training of the Aloe*+BERT.

## Evaluation
* Evaluations for the descriptive and counterfactual questions are straightforward.
* For planning based task evaluation, please refer to the [evaluations.md](evaluation/evaluations.md) for step by step instructions.

## Acknowledgement
This work is supported by NSF and DARPA projects. We also thank the David Ding for timely feedback to reproduce the results of PyTorch version of the Aloe on CLEVRER dataset. 

## Citation
Please consider citing the paper if you find it relevant or useful. 
```
@inproceedings{patel2022cripp,
    title = "{CRIPP-VQA}: Counterfactual Reasoning about Implicit Physical Properties via Video Question Answering",
    author = " Patel, Maitreya and 
        Gokhale, Tejas and 
        Baral, Chitta and
        Yang, Yezhou",
    booktitle = "Proceedings of the 2022 Conference on Empirical Methods in Natural Language Processing",
    year = "2022",
}
```

## Issues
For technical concerns please create the GitHub issues. A quick way to resolve any issues would be to reach out to the author at [maitreya.patel@asu.edu](mailto:maitreya.patel@asu.edu).
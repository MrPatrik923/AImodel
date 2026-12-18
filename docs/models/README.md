# Model artifacts and manifests

## Local model loading

The RT-DETRv2 adapter loads a local checkpoint directory. For registration in the model
registry, package that directory as a ZIP artifact (preserving the Hugging Face directory
contents such as config.json, preprocessor_config.json and model.safetensors); the worker
verifies the ZIP SHA-256 and safely extracts the bundle before loading. A direct local
directory can still be used for the development fallback setting.

    from linecrossing.detectors.rtdetrv2 import RTDETRv2Detector

    detector = RTDETRv2Detector.from_pretrained(
        "/srv/linecrossing/models/rtdetrv2-candidate",
        device="cuda",
        confidence_threshold=0.35,
    )

The extracted directory must contain the Hugging Face model configuration, weights and image processor
files saved for RT-DETRv2. The loader sets local_files_only=True; it does not fetch files
from an external hub at runtime. The model's id2label metadata is used to locate the
person class unless person_class_id is explicitly supplied.

## ByteTrack

Install the official FoundationVision/ByteTrack project and its dependencies separately.
The adapter calls BYTETracker.update(detections, img_info, img_size), where detector
boxes use original-frame pixel coordinates and both size arguments are the current frame
(height, width). The adapter returns project-owned TrackObservation objects and track
IDs that disappeared from the active output are passed to CrossingEngine.on_track_lost.

The absence of a track from one frame conservatively clears an unconfirmed crossing. This
avoids confirming an event across an observation gap, at the cost of potentially missing
a true crossing during a short occlusion.

## Required model manifest

Keep a JSON manifest next to the checkpoint in the artifact store, not in Git if it includes
private paths or credentials. Every release candidate must record at least:

- model_id and semantic version;
- architecture and upstream code URL;
- checkpoint artifact path and SHA-256;
- code license and checkpoint/weights license as separate fields;
- source dataset identifiers, their versions, licensing and permission evidence;
- class map and person class ID;
- preprocessing and inference configuration, including image size, confidence threshold
  and device;
- evaluation report path and SHA-256;
- Python and dependency lock versions;
- training run ID, source revision and date, if fine-tuned.

Example manifest:

    {
      "model_id": "rtdetrv2-person",
      "version": "0.1.0",
      "architecture": "RT-DETRv2",
      "code_source": "https://github.com/lyuwenyu/RT-DETR",
      "code_license": "Apache-2.0",
      "weights_source": "REPLACE_WITH_EXACT_CHECKPOINT_SOURCE",
      "weights_license": "REQUIRES_REVIEW",
      "weights_path": "models/rtdetrv2-person/model.safetensors",
      "sha256": "REPLACE_WITH_64_HEX_SHA256",
      "person_class_id": 0,
      "confidence_threshold": 0.35,
      "input_size": [640, 640],
      "dataset_versions": [],
      "evaluation_report": null,
      "training_run_id": null
    }

Do not promote a model if the checkpoint hash differs from the manifest, if the license
evidence is incomplete, or if the event-level evaluation gate has not passed. A permissive
license on source code does not establish rights for the weights, images or dependencies.


## Packaging a checkpoint for the registry

Create a ZIP from the *contents* of the validated local checkpoint directory (not the parent
directory), for example:

    cd /path/to/validated-checkpoint
    zip -r ../rtdetrv2-person-0.1.0.zip .

Copy the archive into the shared artifact store, for example
`models/rtdetrv2-person-0.1.0.zip`, calculate its SHA-256, and use that relative artifact
path and exact hash in ModelManifest. Do not put the archive in Git. The model registry
stores the checksum and license evidence; the inference worker rechecks the checksum on
every new worker/model load.

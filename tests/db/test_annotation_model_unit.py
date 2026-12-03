from src.DBDefinitions.Domain_Annotation.AnnotationModel import AnnotationModel


def test_annotation_model_can_be_created_empty_for_loader_insert():
    annotation = AnnotationModel()

    assert annotation.entity_id is None
    assert annotation.entity_type_id is None
    assert annotation.title is None
    assert annotation.owner_id is None
    assert annotation.content is None

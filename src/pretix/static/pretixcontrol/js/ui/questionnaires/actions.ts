import * as api from './api'

export let lastActionTimestamp = 0

export function setLastAction () {
	lastActionTimestamp = Date.now()
}

function updateObjectsInArray (existingArray, updateArray) {
	if (!(existingArray instanceof Array)) existingArray = []
	existingArray = existingArray.slice(0, updateArray.length)
	for (let i = 0; i < existingArray.length; i++)
		Object.assign(existingArray[i], updateArray[i])
	existingArray.push(...updateArray.slice(existingArray.length))
	return existingArray
}

export function saveQuestionnaire (questionnaire) {
	let result
	questionnaire._loading = true
	if (questionnaire.id) {
		result = api.updateQuestionnaire(questionnaire.id, questionnaire)
	} else {
		result = api.createQuestionnaire(questionnaire)
	}
	result = result.then(d => {
		questionnaire.id = d.id
		questionnaire.rows = updateObjectsInArray(questionnaire.rows, d.rows)
		questionnaire._err_mes = null
		questionnaire._loading = false
		return d
	}, err => {
		questionnaire._err_mes = err
		questionnaire._loading = false
		return err
	})
	setLastAction()
	return result
}
